"""Fictional messages, simulated discovery and local model excerpts only."""
import json
import unittest
from offercheck.usage import Ledger, Limits
from unittest.mock import patch

from offercheck.api import create_app
from offercheck.assessment import public_fields, research_fields
from offercheck.context import enrich, occupation
from offercheck.ingestion import extract
from offercheck.providers import Demo, request_for
from offercheck.workflow import Investigation
from test_dashboard import request

INVITE = """Organizer: Laurel Forge
Program: Coastal Mapping
Role: 8–14 months
Training and internship with a stipend of 300 credits.
Training fees apply. In partnership with Umber Systems.
Certificate in mapping. Apply via Google Forms.
https://forms.gle/PrivateMarker"""


class Cases(unittest.IsolatedAsyncioTestCase):
    def test_claims_and_role_boundaries(self):
        result = extract(INVITE)
        info = result["opportunity"]
        self.assertEqual(info["kind"], "Combined training and internship program")
        self.assertEqual(result["fields"]["company"], "Laurel Forge")
        self.assertNotIn("title", result["fields"])
        for key, value in dict(duration="8–14 months", program="Coastal Mapping",
                               fees="fees", compensation="stipend", partnerships="Umber Systems",
                               qualifications="Certificate", channel="Google Forms").items():
            self.assertIn(value, INVITE[slice(*info["claims"][key][0])])
        for title in ("6–12 months", "Contract 12 weeks", "three to six months",
                      "Paid Internship", "Full-time", "4-month internship", "12 months (part time)"):
            self.assertEqual(occupation(title), "")
            self.assertNotIn("title", enrich(title, extract(title), [{"kind":"title","quote":title}])["fields"])
        self.assertEqual(occupation("Part time Cartographer for 9 months"), "Cartographer")

    async def test_varied_advertisements(self):
        for text, kind, level in [
                ("Pay a course fee for ceramic training. No placement guaranteed.", "Paid training", "Inconclusive"),
                ("Internship. Pay a deposit to start work.", "Internship", "High risk"),
                ("Internship in partnership with Sable Labs.", "Internship", "Inconclusive"),
                ("Campus recruitment. Apply via Microsoft Forms.", "Campus", "Inconclusive"),
                ("Campus drive. Send your password to join.", "Campus", "High risk"),
                ("Bootcamp tuition due. Guaranteed placement.", "Paid training", "Caution"),
                ("Training and internship. Fee required to receive the job.", "Combined", "High risk"),
                ("Freelance illustration project.", "Freelance", "Inconclusive"),
                ("Employment offer. Apply through Typeform.", "Employment", "Inconclusive"),
                ("Can we talk tomorrow?", "Unclear", "Inconclusive"),
                (INVITE, "Combined", "Inconclusive")]:
            with self.subTest(text=text[:22]):
                result = await Investigation(Demo(), lambda _: None).run("Laurel Forge", "", message=text)
                self.assertTrue(result["opportunity"].startswith(kind))
                self.assertEqual(result["risk"], level)
                if level == "Inconclusive":
                    self.assertEqual(result["heuristic_points"], 0)

    async def test_consent_and_research(self):
        message = "Date: 2016-08-20\n" + INVITE
        payload = dict(company="Laurel Forge", title="", message=message)
        terms = json.loads((await request("/preview", payload))[2])
        self.assertEqual(terms["program"], "Coastal Mapping")
        app = create_app(live=True, ledger=Ledger(Limits(), ":memory:"))
        with patch("offercheck.api.Live") as client:
            for invalid in (dict(terms, program="Other"), dict(terms, reviews="custom"),
                            public_fields("Laurel Forge", "")):
                self.assertEqual((await request("/investigate", dict(payload, mode="live", confirmed=invalid), app=app))[0], 422)
            client.assert_not_called()
        calls = {}
        class Sources(Demo):
            def execute(self, session, provider, employer, role, target, fallback):
                calls[provider] = request_for(provider, employer, role, target, fallback)
                if provider in ("exa","tavily"):
                    return {"results":[{"url":"https://academy.edu/reviews",
                                        "title":"Laurel Forge training reviews and accreditation"},
                                       {"url":"http://local/", "title":"Laurel Forge tuition"}]}
                return super().execute(session, provider, employer, role, target, fallback)
        result = await Investigation(Sources(), lambda _: None).run(**payload, confirmed=terms)
        self.assertEqual(set(calls), {"exa","tavily","gleif","companyenrich"})
        for private in ("PrivateMarker","Umber","Google Forms","2016","8–14"):
            self.assertNotIn(private, str(calls))
        self.assertIn("fees refund", str(calls["exa"]))
        self.assertIn("partnerships", str(calls["tavily"]))
        leads = [i for i in result["evidence"] if i["check"]=="context" and i["source"] in ("exa","tavily")]
        self.assertEqual(len(leads), 2)
        self.assertTrue(all(i["state"]=="unverified" and "Historical" in i["detail"] for i in leads))

    async def test_suggestion_roundtrip(self):
        text = "We promise immediate employment. Wire funds. Use our external portal."
        rows = [{"kind":"payment","quote":"Wire funds"}, {"kind":"promise","quote":"promise immediate employment"},
                {"kind":"off_channel","quote":"external portal"}]
        app = create_app(contextual=True)
        with patch("offercheck.context.model_rows",return_value=rows):
            data = json.loads((await request("/extract",dict(message=text),app=app))[2])
        suggestions = [dict(kind=s["kind"], quote=text[s["start"]:s["end"]]) for s in data["spans"]]
        async def assess(values):
            _, _, body = await request("/investigate", dict(company="",title="",message=text,suggestions=values),app=app)
            return json.loads(body.strip().split("data: ")[-1])
        checked = await assess(suggestions)
        self.assertEqual(checked["risk"], "Caution")
        self.assertEqual(sum(i["source"]=="validated local suggestion" for i in checked["evidence"]), 3)
        rejected = await assess([{"kind":"payment","quote":"Send funds now"},
                                 {"kind":"score","quote":"Wire funds"},{"kind":"promise","quote":"external portal"}])
        self.assertEqual(rejected["heuristic_points"], 0)
        self.assertEqual(rejected["evidence"], (await assess([]))["evidence"])

    async def test_organization_search_without_role(self):
        terms = research_fields("Kite Foundry", "", "", False)
        result = await Investigation(Demo(),lambda _:None).run("Kite Foundry","",confirmed=terms)
        self.assertIn("official website",result["providers"]["exa"])
        self.assertIn("Skipped",result["providers"]["firecrawl"])

    async def test_conflicting_fee_terms_and_negation(self):
        text = "We never charge fees. Pay a processing fee to secure the internship."
        result = await Investigation(Demo(),lambda _:None).run("", "", message=text)
        self.assertEqual(result["heuristic_points"], 40)
        self.assertTrue(any(i["state"]=="contradicted" for i in result["evidence"]))
        warning = "No training fees. Never wire funds. No guaranteed placement."
        result = await Investigation(Demo(),lambda _:None).run("", "", message=warning,
            suggestions=[{"kind":"payment","quote":"wire funds"}])
        self.assertEqual(result["heuristic_points"], 0)
        self.assertFalse(any(i["source"]=="validated local suggestion" for i in result["evidence"]))

    async def test_program_limits_and_private_name(self):
        text = "Briar Studio invites applicants to a training program.\nProgram: https://invalid.example/test"
        self.assertEqual(extract(text)["fields"]["company"], "Briar Studio")
        self.assertNotIn("program",research_fields("Briar Studio","",text,False))
        events = []
        await Investigation(Demo(),events.append,budget=3).run("Briar Studio","",message=text)
        calls = [e["provider"] for e in events if e["stage"]=="execution_started"]
        self.assertEqual(len(calls),3)
        self.assertEqual(len(set(calls)),3)
        self.assertNotIn("firecrawl",calls)
