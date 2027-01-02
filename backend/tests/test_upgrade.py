"""Offline synthetic evidence. No live validation or replay."""
from datetime import date
import json
import unittest
from unittest.mock import patch

from offercheck.assessment import EMPLOYERS, research_fields
from offercheck.context import dated_message
from offercheck.mcp import Failure
from offercheck.opportunity import profile
from offercheck.providers import Demo, Local, PublicPage, approved_page, normalize_body, request_for
from offercheck.workflow import Investigation


class Regression(unittest.IsolatedAsyncioTestCase):
    async def test_screening_and_pay(self):
        text = ("Weekly compensation of USD 450. Work 3–4 hours per week. "
                "No previous experience or formal interview required. Move to personal email.")
        result = await Investigation(Local(),lambda _:None).run("CORESTAFF","",message=text)
        self.assertEqual(result["economics"]["hourly"],[112.5,150])
        self.assertEqual(result["economics"]["pay"]["frequency"],"week")
        self.assertTrue({"selection","reward","channel"} <= {i.get("rule") for i in result["evidence"]})
        self.assertGreaterEqual(result["heuristic_points"],40)
        self.assertIsNone(dated_message("On Fri, Jan 1, 2027 at 9 AM someone wrote:", date(2027,1,1)))
        self.assertTrue(dated_message("Sent: 2025-02-01",date(2027,1,1)))

    async def test_course(self):
        text = ("Course: CS50x\nAn educational course, NOT employment or an internship. "
                "Materials are free. A verified certificate is optional and paid. 60 hours.")
        result = await Investigation(Local(),lambda _:None).run("Harvard University","",message=text)
        self.assertEqual(result["opportunity"],"Standalone educational course")
        self.assertEqual(result["heuristic_points"],0)
        self.assertFalse({"fees","conditional","refund","vacancy","sender","registry"} & set(result["objectives"]))
        self.assertIn("optional",result["advice"])
        self.assertIn("materials",result["objectives"])
        self.assertEqual(profile("Student representative for the campus")["kind"],"Campus ambassador or student representative")
        self.assertNotEqual(profile("This is not an internship.")["kind"],"Internship")

    def test_nested_results(self):
        for provider in ("exa","tavily"):
            row={"title":"Lab","url":"https://example.edu/course","snippet":"Lab course"}
            self.assertEqual(normalize_body(provider,{"data":json.dumps({"results":[row]})})["results"],[row])
            for invalid in ({"success":False,"results":[]},{"data":"not json"},{"results":[{}]}):
                with self.assertRaises((Failure,ValueError)):
                    normalize_body(provider,invalid)
        self.assertEqual(normalize_body("companyenrich",{"data":{"items":[{"name":"Lab","domain":"WWW.LAB.ORG"}]}})["companies"][0]["domain"],"lab.org")
        self.assertEqual(normalize_body("gleif",{"result":{"data":[]}}),{"data":[]})
        data={"success":True,"data":{"metadata":{},"markdown":"A course"}}
        self.assertEqual(normalize_body("firecrawl",{"result":data}),data)

    def test_pages(self):
        for host,path,owner in [("careers.microsoft.com","v2/global/en/students/explore.html","Microsoft"),
                                ("cs50.harvard.edu","x/2027/weeks/1/","Harvard University"),
                                ("www.edx.org","learn/computing/course","edX")]:
            page=PublicPage("https://"+host+"/"+path,owner)
            self.assertTrue(approved_page(page,EMPLOYERS[0]))
            for suffix in ("?token=x","/../admin","/forms","/apply","/file.pdf","/login"):
                self.assertFalse(approved_page(PublicPage(page.url+suffix,owner),EMPLOYERS[0]))

    async def test_gsoc_exact_publication_only(self):
        from offercheck.research import publisher
        from offercheck.providers import link
        home="https://summerofcode.withgoogle.com/"
        faq="https://developers.google.com/open-source/gsoc/faq"
        google=next(e for e in EMPLOYERS if e.brand=="Google")
        for url in (home,faq,home+"apply",faq+"/unrelated",home+"login",
                    "https://summerofcode.withgoogle.com.example.org/"):
            expected=url in (home,faq)
            self.assertEqual(bool(link(url) and publisher(link(url).hostname,url)=="Google"),expected)
            self.assertEqual(approved_page(PublicPage(url,"Google"),google),expected)
        class Synthetic(Demo):
            def execute(self,session,provider,employer,role,target,fallback):
                if provider=="exa":
                    return {"results":[dict(title="Google Summer of Code",url=home,
                        text="Google Summer of Code is an open source program. Apply via this site.")]}
                return {"companies":[],"data":[],"results":[]}
        message=("Program: Google Summer of Code\nOrganizer: Google\n"
                 "Open-source contributor program. Apply via "+home)
        result=await Investigation(Synthetic(),lambda _:None,budget=5).run("Google","",message=message)
        checks={i["check"] for i in result["evidence"] if i["state"]=="supported" and i.get("publisher")=="summerofcode.withgoogle.com"}
        self.assertTrue({"program","channel"}<=checks,checks)

    async def test_program_after_directory_miss(self):
        url="https://careers.microsoft.com/v2/global/en/students/explore.html"
        text="Explore Microsoft Internship. Duration: 12 weeks. Apply via "+url
        calls=[]
        class Fixture(Demo):
            def execute(self,session,provider,employer,role,target,fallback):
                calls.append(request_for(provider,employer,role,target,fallback))
                if provider=="exa":
                    return {"data":{"results":[dict(title="Explore Microsoft Internship",url=url,
                        highlights=["Explore Microsoft is a 12-week internship. Apply via our careers page."])]}}
                return {"companies":[],"data":[],"results":[]}
        result=await Investigation(Fixture(),lambda _:None).run("Microsoft","",message=text)
        self.assertFalse(set(result["unresolved"]) & {"program","duration","channel"})
        self.assertFalse(set(result["objectives"]) & {"fees","conditional","sender"})
        self.assertNotIn("refund",result["advice"])
        self.assertNotIn(url,str(calls))
        self.assertTrue(any(i.get("excerpt") for i in result["evidence"]))

    async def test_adaptive_partners_and_domain(self):
        text=("Program: Lake Studies\nTraining and internship. Training fees apply. "
              "Partnerships with IBM, Microsoft, Deloitte, Cognizant, Infosys and Oracle.")
        calls=[]
        class Fixture(Demo):
            def execute(self,session,provider,employer,role,target,fallback):
                calls.append(request_for(provider,employer,role,target,fallback))
                if provider=="companyenrich":
                    return {"data":[{"name":"Lake Lab","domain":"lakelab.in"}]}
                return {"results":[],"data":[]}
        result=await Investigation(Fixture(),lambda _:None,budget=12).run("Lake Lab","",message=text)
        self.assertIn("lakelab.in",str(calls))
        self.assertEqual(sum("include_domains" in c.get("body",{}) for c in calls),6)
        self.assertEqual(sum(k.startswith("Partner · ") for k in result["unresolved"]),6)
        self.assertLessEqual(len(calls),12)
        self.assertEqual(len(calls),len(result["trace"]))
        self.assertEqual(len(calls),len(set(map(str,calls))))

    async def test_independent_publication_and_redirect(self):
        origin="https://careers.microsoft.com/students/programs/river"
        text="Program: River Lab\nInternship. Duration: 8 weeks."
        class Site(Demo):
            destination=origin+"/"
            def execute(self,session,provider,employer,role,target,fallback):
                request_for(provider,employer,role,target,fallback)
                if provider=="exa":
                    return {"results":[dict(title="Microsoft River Lab internship",url=origin)]}
                if provider=="firecrawl":
                    return {"success":True,"data":{"metadata":{"statusCode":200,"sourceURL":origin,
                        "url":self.destination,"redirects":[self.destination]},
                        "markdown":"River Lab is an 8-week internship at Microsoft."}}
                return {"results":[],"data":[],"companies":[]}
        for destination,valid in [(origin+"/",True),(origin+"/forms",False),("https://localhost/private",False)]:
            site=Site()
            site.destination=destination
            result=await Investigation(site,lambda _:None).run("Microsoft","",message=text)
            self.assertEqual("duration" not in result["unresolved"],valid)
            self.assertEqual("validation" in result["diagnostics"]["firecrawl"],not valid)

    async def test_directory_failure_does_not_stop_research(self):
        from offercheck.assessment import public_fields
        calls=[]
        class Empty(Demo):
            def execute(self,session,provider,employer,role,target,fallback):
                calls.append((provider,request_for(provider,employer,role,target,fallback)))
                if provider=="companyenrich":
                    raise TimeoutError()
                return {"data":[],"results":[]}
        result=await Investigation(Empty(),lambda _:None).run("Birch","Analyst",confirmed=public_fields("Birch","Analyst"))
        self.assertIn("official careers",str(calls))
        self.assertEqual([p for p,_ in calls].count("companyenrich"),1)
        self.assertIn("timeout",result["diagnostics"]["companyenrich"])

    def test_public_region_consent_and_linux(self):
        from offercheck import context, ingestion
        message="Program: Green Valley\nInternship\nProgram location: Bengaluru\nLocation: PrivateMarker"
        terms=research_fields("Birch","",message,False)
        self.assertEqual(terms["region"],"Bengaluru")
        self.assertNotIn("PrivateMarker",str(terms))
        with patch("sys.platform","linux"):
            self.assertIsNone(context.model_rows(message))
            self.assertFalse(ingestion.available() or ingestion.pdf_available())
            self.assertEqual(ingestion.extract(message)["opportunity"]["kind"],"Internship")
