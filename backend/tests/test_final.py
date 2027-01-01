"""All providers here use fictional data or in-process stubs."""
import json
import unittest
from offercheck.usage import Ledger, Limits
from unittest.mock import patch

from offercheck.api import create_app
from offercheck.assessment import indicators, public_fields, rating, report
from offercheck.ingestion import extract
from offercheck.providers import Demo, request_for
from offercheck.scenarios import SAMPLES
from offercheck.workflow import Investigation
from test_dashboard import request


class FinalChecks(unittest.IsolatedAsyncioTestCase):
    def test_all_boundaries_with_gaps(self):
        for points, band in [(0, "Few detected warning signs"), (19, "Few detected warning signs"),
                             (20, "Caution"), (39, "Caution"), (40, "High risk"),
                             (69, "High risk"), (70, "Very high risk"), (89, "Very high risk"),
                             (90, "Critical risk"), (100, "Critical risk"), (140, "Critical risk")]:
            score, actual, risk = rating(points, True)
            self.assertEqual(actual, band)
            self.assertEqual(risk, "Inconclusive" if points < 20 else band)
            self.assertEqual(score, min(points, 100))

    def test_critical_and_benign(self):
        for text in ("Send your bank details.", "Please email a copy of your passport.",
                     "Provide your verification code.", "Pay a deposit."):
            self.assertEqual(report(list(indicators(text)), "synthetic")["band"], "High risk")
        for text in ("Dear students, please review this internship.",
                     "Never share your bank details. Do not send your password.",
                     "Earn $12 for 30 minutes of work.",
                     "We offer a remote position as a Software Engineer.",
                     "We will pay $800 per week.", list(SAMPLES.values())[-1]):
            self.assertFalse(list(indicators(text)))
        self.assertEqual(len(list(indicators("Never pay a fee, but send your password."))), 1)

    def test_student_combo(self):
        flags = list(indicators(list(SAMPLES.values())[3]))
        self.assertEqual(len(flags), 4)
        self.assertTrue(any("student" in item["detail"] for item in flags))
        self.assertFalse(list(indicators("Dear students, no application required.")))

    async def test_message_only(self):
        with patch.object(Demo, "discover") as discover:
            code, _, body = await request("/investigate", dict(company="", title="", message="Send your OTP."))
            self.assertEqual(code, 200)
            result = json.loads(body.strip().splitlines()[-1][6:])
            self.assertEqual(result["risk"], "High risk")
            self.assertTrue(all(reason.startswith("Skipped") for reason in result["providers"].values()))
            discover.assert_not_called()
        self.assertEqual((await request("/investigate", dict(company="", title="")))[0], 422)

    def test_headers_and_ambiguity(self):
        item = extract("Sent by ： Team <x @ cedar . example>\nOn 12 March 2017 someone wrote:\n"
                       "We are pleased to offer you the position of Product Designer at Cedar.")
        self.assertEqual(item["fields"], {"domain":"cedar.example","company":"Cedar","title":"Product Designer"})
        self.assertEqual(item["archive_year"], "2017")
        self.assertIn("domain", extract("From: x@cedar.example\nReply To: y@other.example")["ambiguous"])
        self.assertIn("title", extract("Role: Analyst\nOffer: Designer at Cedar.")["ambiguous"])

    async def test_approved_year_only(self):
        calls = []
        class Capture(Demo):
            def execute(self, client, provider, employer, role, target, fallback):
                calls.append(request_for(provider, employer, role, target, fallback))
                return super().execute(client, provider, employer, role, target, fallback)
        message = "Sent: 12 March 2018\nPrivate-marker"
        approved = dict(public_fields("Microsoft", ""), year="2018")
        result = await Investigation(Capture(), lambda _: None).run(
            "Microsoft", "Analyst", message=message, confirmed=approved)
        self.assertIn("archived 2018", str(calls))
        for term in ("March", "Private-marker", "Analyst"):
            self.assertNotIn(term, str(calls))
        self.assertIn("Skipped", result["providers"]["exa"])
        self.assertEqual(len(calls), 3)
        app = create_app(live=True, ledger=Ledger(Limits(), ":memory:"))
        with patch("offercheck.api.Live") as client:
            for year in ("2019", "2018 extra"):
                payload = dict(company="Microsoft", title="", mode="live", message=message,
                               confirmed=dict(approved, year=year))
                self.assertEqual((await request("/investigate", payload, app=app))[0], 422)
            client.assert_not_called()

    async def test_duplicate_listings(self):
        class Many(Demo):
            def execute(self, *args):
                body = super().execute(*args)
                if args[1] == "exa":
                    body["results"].append(dict(body["results"][0],
                        url="https://apply.careers.microsoft.com/careers/job/11111111"))
                return body
        for ref, expected in [("", "Inconclusive"), ("00000000", "Few detected warning signs")]:
            result = await Investigation(Many(), lambda _: None).run(
                "Microsoft", "Software Engineer", "microsoft.com", reference=ref)
            self.assertEqual(result["risk"], expected)
            self.assertEqual(result["providers"]["firecrawl"].startswith("Skipped"), not ref)

    async def test_failed_registry_does_not_verify(self):
        class Failed(Demo):
            def execute(self, *args):
                if args[1] == "gleif":
                    raise ValueError("private-marker")
                return super().execute(*args)
        events = []
        result = await Investigation(Failed(), events.append).run("Microsoft", "Software Engineer", "microsoft.com")
        self.assertEqual(result["risk"], "Inconclusive")
        self.assertEqual(result["unresolved"], ["registry"])
        self.assertNotIn("private-marker", str((events, result)))
        self.assertEqual(sum(e["provider"]=="gleif" and e["stage"]=="execution_started" for e in events), 1)

    async def test_design_assets(self):
        for path, terms in [("/", ("A real company.", "A fake offer?", "Try an example", "Produck", "Screenshot / PDF")),
                            ("/dashboard.css", ("@media(max-width:520px)", "@media(max-width:830px)",
                             "prefers-reduced-motion", ".hero", ".previewCard", "#workspace:not([hidden]) + #printout")),
                            ("/dashboard.js", ("report.band", "report.providers", "confirmPublic", "window.print()"))]:
            status, _, body = await request(path)
            self.assertEqual(status, 200)
            for term in terms:
                self.assertIn(term, body)
