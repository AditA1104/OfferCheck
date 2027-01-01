"""Fictional messages only. Native inference and every external operation are isolated."""
import json
import unittest
from unittest.mock import patch

from offercheck import context
from offercheck.api import create_app
from offercheck.assessment import indicators, public_fields, report
from offercheck.ingestion import extract
from offercheck.providers import Demo, request_for
from offercheck.workflow import Investigation
from test_dashboard import request


class Reasoning(unittest.IsolatedAsyncioTestCase):
    def test_schedules_and_vague_work(self):
        for role in ("Part-time", "full time job", "Flexible online work", "Remote position"):
            self.assertNotIn("title", extract("Role: " + role)["fields"])
            self.assertEqual(public_fields("Cedar", role)["title"], "")
        data = extract("Position: Part-time Marine Biologist")
        self.assertEqual(data["fields"], {"employment":"Part-time","title":"Marine Biologist"})

    def test_grounded_context(self):
        text = "🌊 Cedar Works needs an illustrator. Move all replies to my personal chat."
        data = context.enrich(text, extract(text), [
            {"kind":"company", "quote":"Cedar Works"}, {"kind":"title","quote":"Engineer"},
            {"kind":"pressure","quote":"You must pay"}, {"kind":"score","quote":"Cedar Works"},
            {"kind":"off_channel","quote":"Move all replies to my personal chat"}])
        self.assertEqual(data["fields"], {"company":"Cedar Works"})
        self.assertEqual(len(data["spans"]), 1)
        span = data["spans"][0]
        self.assertTrue(span["advisory"])
        self.assertEqual(text[span["start"]:span["end"]], "Move all replies to my personal chat")
        self.assertEqual(report(list(indicators(text)), "synthetic")["heuristic_points"], 0)

    def test_negation_repeated_and_ordinary_pay(self):
        ordinary = ("Never pay a registration fee. Do not share your password. "
                    "Earn $25 per hour. Full time job. Start immediately. We pay ₹60,000.")
        self.assertEqual(list(indicators(ordinary)), [])
        text = "Never pay a fee. Pay a registration fee. Pay a registration fee."
        items = list(indicators(text))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["points"], 40)
        self.assertEqual(text[slice(*items[0]["span"])], "Pay a registration fee")

    async def test_personal_account_and_multiple_signals(self):
        text = ("From: Recruiter <fictional@gmail.com>\n🌙 Simple tasks. Earn ₹5,000 daily "
                "for 15 minutes of work. Contact me on WhatsApp.")
        result = await Investigation(Demo(),lambda e:None).run("Cedar","", "gmail.com", text)
        self.assertEqual(result["heuristic_points"], 55)
        scored = [item for item in result["evidence"] if item["points"]]
        self.assertEqual(len(scored), 4)
        for item in scored:
            self.assertTrue(text[slice(*item["span"])])
        self.assertNotIn("fictional@", json.dumps(result))

    async def test_date_guard(self):
        for date in ("2018-03-20","Thu, 14 Mar 2019 12:00:00 +0000","Jan 2, 2016","02/01/16"):
            events = []
            text = "Date: " + date + "\nRole: Software Engineer"
            result = await Investigation(Demo(), events.append).run(
                "Microsoft","Software Engineer","microsoft.com",text)
            self.assertIn("vacancy",result["unresolved"])
            self.assertEqual(result["heuristic_points"], 0)
            self.assertFalse(any(e["provider"] == "firecrawl" for e in events))
            self.assertIn("official website", result["providers"]["exa"])
            check = next(i for i in result["evidence"] if i["check"]=="vacancy")
            self.assertEqual(text[slice(*check["span"])],date)

    async def test_independent_evidence_and_budget(self):
        calls = []
        class Ambiguous(Demo):
            def execute(self, session, provider, employer, role, target, fallback):
                calls.append(request_for(provider, employer, role, target, fallback))
                if provider=="companyenrich":
                    return {"companies":[{"name":"Cedar","domain":domain}
                                         for domain in ("cedar.io","cedar.net")]}
                if provider=="tavily":
                    return {"results":[{"title":"Cedar company profile","url":"https://registry.example/profile"}]}
                return {"data":[]}
        result = await Investigation(Ambiguous(), lambda e:None).run(
            "Cedar","Artist", message="Private fictional text",confirmed=public_fields("Cedar","Artist"))
        self.assertEqual(len(calls),3)
        self.assertIn("registration",calls[-1]["body"]["query"])
        self.assertNotIn("Private",str(calls))
        self.assertIn("employer",result["unresolved"])
        self.assertTrue(any("registry.example" in i["detail"] for i in result["evidence"]))

    async def test_model_unavailable(self):
        with patch.object(context,"model_rows",return_value=None):
            status, _, body = await request("/extract",{"message":"Role: Full-time\nJoin us on Telegram."},
                                             app=create_app(contextual=True))
        self.assertEqual(status,200)
        data = json.loads(body)
        self.assertEqual(data["engine"],"rules")
        self.assertNotIn("title",data["fields"])
        self.assertEqual(len(data["spans"]),1)

    async def test_archived_without_header(self):
        status, _, body = await request("/investigate",dict(company="Microsoft",
            title="Software Engineer", historical=True, mode="synthetic"))
        self.assertEqual(status,200)
        self.assertIn("official website",body)
        self.assertIn("Current vacancies cannot verify",body)

    def test_split_ocr_fields_keep_offsets(self):
        text = ("Employer:\nCedar Works\nFrom:\nteam @ cedar . example\n"
                "Position: Contract Manager\nSend your OTP.")
        result = extract(text)
        self.assertEqual(result["fields"], {"company":"Cedar Works", "domain":"cedar.example",
                                           "title":"Contract Manager"})
        self.assertEqual(text[slice(*next(indicators(text))["span"])], "Send your OTP")

    async def test_model_suggestions_cannot_change_score(self):
        text = "Cedar Works is hiring. Act now. Meet me in the back office."
        rows = [{"kind":"company","quote":"Cedar Works"},
                {"kind":"off_channel","quote":"Meet me in the back office"},
                {"kind":"pressure","quote":"Act now"},
                {"kind":"title","quote":"Part time"},
                {"kind":"unknown","quote":"Act now"}]
        with patch.object(context,"model_rows",return_value=rows):
            _, _, body = await request("/extract",{"message":text},app=create_app(contextual=True))
        extracted = json.loads(body)
        self.assertEqual(extracted["engine"], "on-device")
        self.assertEqual(extracted["fields"], {"company":"Cedar Works"})
        self.assertEqual(len(extracted["spans"]), 1)
        self.assertNotIn("Move to another channel",str(extracted["spans"]))
        result = await Investigation(Demo(),lambda e:None).run("Cedar Works","",message=text)
        self.assertEqual(result["heuristic_points"],10)
        self.assertNotIn("back office",json.dumps(result))

    async def test_ocr_runtime_failure_is_sanitized(self):
        from offercheck import ingestion
        with patch.object(ingestion,"available",return_value=True), patch.object(
                ingestion,"recognize",side_effect=ingestion.VisionUnavailable("hidden")):
            status, _, body = await request("/ocr",b"fake",mime=b"image/png")
        self.assertEqual(status,503)
        self.assertNotIn("hidden",body)
