"""Synthetic release cases. All external evidence is supplied by in-process fixtures."""
from datetime import date
import unittest
from unittest.mock import patch

from offercheck import research
from offercheck.assessment import indicators
from offercheck.context import enrich
from offercheck.ingestion import extract
from offercheck.providers import Demo, Local
from offercheck.workflow import Investigation


class ReleaseFixes(unittest.IsolatedAsyncioTestCase):
    async def test_indirect_hiring_demands(self):
        text = ("From: Jamie <sample@micros0ft.example>\n"
                "We are recruiting on behalf of Microsoft.\nPosition: Software Engineer\n"
                "A fully refundable recruitment fee of INR 4,999 is mandatory. "
                "Complete identity and banking verification within 24 hours. "
                "No additional technical interview will be required.")
        data = extract(text)
        fields = data["fields"]
        report = await Investigation(Local(),lambda _:None).run(
            fields["company"], fields["title"], fields["domain"], text)
        self.assertEqual(report["risk"],"Critical risk")
        rules={i.get("rule") for i in report["evidence"] if i["points"]}
        self.assertTrue({"payment","identity","selection","pressure","lookalike"} <= rules)
        self.assertIsNotNone(report["interaction"])
        for row in report["evidence"]:
            if row.get("rule") in ("payment","identity","selection"):
                self.assertTrue(text[slice(*row["span"])])

    def test_paraphrases_and_exceptions(self):
        for text,rule in [
            ("Please settle the one-time security deposit before joining.","payment"),
            ("Required refundable application charge of EUR 85.","payment"),
            ("Banking information must be submitted before the interview.","identity"),
            ("Please furnish your identity documents.","identity"),
            ("No further formal interviews are necessary.","selection")]:
            with self.subTest(text=text):
                self.assertIn(rule,{i["rule"] for i in indicators(text)})
        for text in [
            "No refundable recruitment fee is required.",
            "The refundable joining fee of INR 900 will be paid by the employer.",
            "We do not require identity and banking verification.",
            "A refundable deposit is not required.",
            "Tuition payment is due upon enrollment in this course.",
            "Pay INR 450 for an optional verified certificate.",
            "After joining, submit your bank details through our secure payroll portal.",
            "Complete identity verification through the employee portal for onboarding.",
            "You passed the technical interview. No additional interview is required.",
            "Never submit banking information or pay a security deposit."]:
            with self.subTest(text=text):
                self.assertEqual(list(indicators(text)),[])

    def test_affiliation_not_sender(self):
        text=("Sender: Alex North <alex@fictional.example>\n"
              "I am writing on behalf of Lake Systems.\n"
              "• **Position:** Junior Product Analyst\n"
              "Eligibility: final-year university students\nLocation: Lake Systems")
        fields=enrich(text,extract(text),[
            {"kind":"company","quote":"Alex North"},
            {"kind":"location","quote":"Lake Systems"},
            {"kind":"title","quote":"final-year university students"}])["fields"]
        self.assertEqual(fields,dict(company="Lake Systems",domain="fictional.example",title="Junior Product Analyst"))
        no_employer="From: Alex North <alex@fictional.example>\nOpen to: undergraduate students"
        fields=enrich(no_employer,extract(no_employer),[
            {"kind":"company","quote":"Alex North"},{"kind":"title","quote":"undergraduate students"}])["fields"]
        self.assertEqual(fields,{"domain":"fictional.example"})
        self.assertEqual(extract("Company: Elm Works\nAffiliated with Lake Systems.")["fields"]["company"],"Elm Works")
        self.assertNotIn("company",extract("We are not affiliated with Lake Systems.")["fields"])
        self.assertNotIn("title",extract("Role: Undergraduate students")["fields"])
        self.assertEqual(extract("Position: Lab Assistant | Location: Kochi")["fields"],
                         {"title":"Lab Assistant","location":"Kochi"})

    async def fixture(self,message,body,host="college.edu",domain="agency.example"):
        class Source(Demo):
            def execute(self,session,provider,*args):
                if provider=="exa":
                    return {"results":[dict(title="Lake College · River Studies",url="https://"+host+"/river",
                        publishedDate=date.today().isoformat(),text=body)]}
                return {"companies":[],"data":[],"results":[]}
        with patch.dict(research.PUBLISHERS,{"college.edu":"Lake College"}):
            return await Investigation(Source(),lambda _:None).run("Lake College","",domain,message)

    async def test_sender_unknown(self):
        message="Program: River Studies\nInternship. Apply at https://college.edu/river"
        source="River Studies is an internship. Apply through the published application page."
        result=await self.fixture(message,source)
        self.assertIn("sender",result["unresolved"])
        self.assertEqual(result["headline"],"Program and application route supported · Sender unverified")
        self.assertEqual(result["heuristic_points"],0)
        self.assertIn("does not authenticate",result["summary"])
        danger=await self.fixture(message+"\nPay a registration fee to secure your job.",source)
        self.assertNotIn("headline",danger)
        self.assertGreaterEqual(danger["heuristic_points"],40)

    async def test_course_evidence(self):
        message=("Course: River Studies\nThis is an educational course. You can audit the course at no cost. "
                 "A verified certificate is optional and paid.")
        body=("River Studies teaches field methods in this course. Learners may take the course for free. "
              "You may purchase a verified certificate.")
        result=await self.fixture(message,body)
        for key in ("materials","certification","program"):
            self.assertIn(key,result["objectives"])
            self.assertNotIn(key,result["unresolved"])
        self.assertTrue(any(i.get("excerpt")=="You may purchase a verified certificate"
                            for i in result["evidence"] if i["check"]=="certification"))
        other=await self.fixture(message,body,"college.edu.untrusted.example")
        self.assertTrue({"materials","certification","program"} <= set(other["unresolved"]))
        negated=await self.fixture(message,"River Studies does not offer free access. A paid certificate is not optional.")
        self.assertTrue({"materials","certification"} <= set(negated["unresolved"]))

        different=await self.fixture(message,"River Studies is a course. Other courses provide free access and an optional paid verified certificate.")
        self.assertTrue({"materials","certification"} <= set(different["unresolved"]))

    async def test_training_evidence(self):
        result=await self.fixture("Program: River Studies\nTraining and internship. Training fees apply.",
            "River Studies combines training and an internship. Training costs are INR 800.")
        self.assertNotIn("fees",result["unresolved"])
        self.assertNotIn("program",result["unresolved"])
        self.assertIn("conditional",result["unresolved"])
