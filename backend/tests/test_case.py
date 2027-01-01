"""Local normalization, provenance and contextual scoring boundaries."""
import unittest
from unittest.mock import patch

from offercheck.assessment import indicators, research_fields
from offercheck.case import ReviewedCase
from offercheck.context import enrich
from offercheck.ingestion import extract
from offercheck.providers import PUBLIC_HOSTS, Local
from offercheck.workflow import Investigation


class ReviewedInput(unittest.TestCase):
    def test_reviewed_publisher_heading_and_wrong_suggestions(self):
        text = ("Maple CS50x\nThis educational course is not employment or an internship.\n"
                "Platform: North School\nApply within 4 days. Duration: 12 weeks.")
        with patch.dict(PUBLIC_HOSTS, {"maple.edu":"Maple University"}):
            result = enrich(text, extract(text), [
                dict(kind="reference", quote="CS50x"), dict(kind="company",quote="North School"),
                dict(kind="employment",quote="internship")])
        self.assertEqual(result["fields"], {"company":"Maple"})
        info=result["opportunity"]
        self.assertEqual(info["terms"]["program"],"CS50x")
        for key, value in [("deadline","4 days"),("duration","12 weeks")]:
            self.assertEqual([text[slice(*s)] for s in info["claims"][key]], [value])
        self.assertEqual(result["field_sources"]["company"]["span"],[0,5])

    def test_require_job_context(self):
        for line in ("Registration: VX-618", "Job ID: 450 USD", "Job ID: 2027-10-03",
                     "Location: Area 203", "Job ID: 12-weeks", "Job ID: INR300",
                     "Eligibility: 2027 graduates", "Course code: VX-618"):
            with self.subTest(line=line):
                text="Employer: Pine Agency\n"+line
                quote=line.split(": ")[1].split()[0]
                result=enrich(text,extract(text),[dict(kind="reference",quote=quote)])
                self.assertNotIn("reference",result["fields"])
        self.assertEqual(extract("Job reference: VX-618")["fields"]["reference"],"VX-618")

    def test_independent_field_recovery(self):
        text="Position: Product Analyst\nJob ID: 450 USD"
        case=ReviewedCase.read("Birch Studio","Product Analyst","bad@@domain","450",text)
        self.assertEqual((case.domain,case.reference),("",""))
        self.assertEqual(research_fields(case.company,case.title,text,False)["title"],"Product Analyst")
        case=ReviewedCase.read("invalid@subject","Product Analyst","","AX-500",text)
        self.assertEqual(case.reference,"AX-500")
        self.assertEqual(case.company,"")
        self.assertEqual(research_fields(case.company,case.title,text,False)["title"],"Product Analyst")

    def test_fee_excerpts(self):
        for phrase in ("Mandatory training purchase required for employment",
                       "Non-refundable registration deposit of USD 95 due before joining",
                       "A refundable recruitment fee\nof INR 4,999 is required",
                       "A deposit of USD 45 for equipment is required",
                       "A refundable processing fee of Rs. 1,800 applies before hiring"):
            with self.subTest(phrase=phrase):
                message="Welcome! "+phrase+"."
                matches=[i for i in indicators(message) if i["rule"]=="payment"]
                self.assertEqual(len(matches),1)
                item=matches[0]
                self.assertIn("fee" if "fee" in phrase else "deposit" if "deposit" in phrase else "purchase",
                              message[slice(*item.get("context_span",item["span"]))])

    def test_exceptions(self):
        for text in ("We do not request an onboarding charge.",
                     "No refundable recruitment fee of USD 500 is required.",
                     "You must pay the tuition fee before the course begins.",
                     "The optional certificate costs USD 40.",
                     "For payroll after hiring upload banking details to the secure portal."):
            self.assertFalse({"payment","identity"} & {i["rule"] for i in indicators(text)},text)


class RiskBrief(unittest.IsolatedAsyncioTestCase):
    async def test_payment_remains_visible_after_cap(self):
        text=("A refundable recruitment fee of INR 4,999 is required. Share your OTP. "
              "Submit banking verification before your interview. Respond within 24 hours.")
        report=await Investigation(Local(),lambda _:None).run("Microsoft","Analyst","micros0ft.example",text)
        self.assertEqual(report["heuristic_points"],100)
        self.assertIn("Refundable recruitment fee",report["key_findings"][0]["text"])
        self.assertTrue({"identity","payment","pressure","credentials","lookalike"} <=
                        {i["rule"] for i in report["evidence"] if i["points"]})


class ProgramAuthority(unittest.IsolatedAsyncioTestCase):
    def test_program_subject_and_footer(self):
        text=("Subject: Applications open for Cedar Summer of Design (CSD) 2027\n"
              "An open source contributor program. Participation is not considered employment or an internship.\n"
              "Regards,\nPosition: Bulletin Editor\nCompany: Campus Digest\nJob ID: FE-104")
        result=enrich(text,extract(text),[dict(kind="title",quote="Bulletin Editor"),
                                          dict(kind="employment",quote="internship"),
                                          dict(kind="reference",quote="FE-104")])
        self.assertEqual(result["fields"],{})
        self.assertEqual(result["opportunity"]["kind"],"Open-source contributor program")
        self.assertEqual(result["opportunity"]["terms"]["program"],"Cedar Summer of Design")

    async def test_unverified_application_route(self):
        from offercheck.providers import Demo
        site="https://seeds.org/guide"
        message=("Program: River Seeds\nOrganizer: Fern Labs\nAn open source contributor program.\n"
                 "Information: https://fern.org/about\nApply via "+site)
        for path,description in [("/other","River Seeds applications are open."),
                                 ("/guide","Unofficial River Seeds applications."),
                                 ("/guide","Hill Seeds applications.")]:
            class Source(Demo):
                def execute(self,session,provider,*args):
                    if provider=="exa":
                        return {"results":[dict(url="https://fern.org/about",title="Fern Labs",
                            text="Fern Labs runs the River Seeds program. Apply for River Seeds at "+site)]}
                    if provider=="tavily":
                        return {"results":[dict(url="https://seeds.org"+path,title="River Seeds",content=description)]}
                    return {"companies":[],"data":[],"results":[]}
            with patch.dict(PUBLIC_HOSTS,{"fern.org":"Fern Labs"}):
                report=await Investigation(Source(),lambda _:None).run("Fern Labs","","",message)
            self.assertIn("channel",report["unresolved"])
            self.assertNotIn("program",report["unresolved"])
            self.assertNotIn("firecrawl",[step["provider"] for step in report["trace"]])

class DocumentLists(unittest.TestCase):
    def test_list_scores_once(self):
        text="Pay a refundable deposit.\nRequired documents:\n- Aadhaar card\n- PAN\n- Bank account details"
        docs=[i for i in indicators(text) if i["rule"]=="identity"]
        self.assertEqual(len(docs),1)
        self.assertEqual(set(docs[0]["documents"]),{"Aadhaar","PAN","Bank information"})

    def test_no_request(self):
        for text in ("Never send PAN or Aadhaar.", "After joining, submit PAN and bank details in the secure payroll portal."):
            self.assertFalse(any(i["rule"]=="identity" for i in indicators(text)))
