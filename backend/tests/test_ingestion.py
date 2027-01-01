import json
import unittest
from offercheck.usage import Ledger, Limits
from unittest.mock import patch

from offercheck import ingestion
from offercheck.assessment import EMPLOYERS, public_fields
from offercheck.mcp import Failure
from offercheck.providers import Demo, request_for
from offercheck.workflow import Investigation
from test_dashboard import request


class Ingestion(unittest.IsolatedAsyncioTestCase):
    async def test_extract(self):
        text = ("From: HR <test@acme.example>\nSubject: Offer – Marine Biologist at Acme\n"
                "Location: Chennai\nJob ID: AX-2024\n🌊 Pay a registration fee now.")
        code, headers, body = await request("/extract", {"message": text})
        self.assertEqual((code, headers[b"cache-control"]), (200, b"no-store"))
        data = json.loads(body)
        self.assertEqual(data["fields"], {"domain":"acme.example", "company":"Acme",
                        "location":"Chennai", "title":"Marine Biologist", "reference":"AX-2024"})
        span = data["spans"][0]
        self.assertIn("registration fee", text[span["start"]:span["end"]])
        self.assertNotIn("test@", body)

    def test_ambiguous_and_absent(self):
        data = ingestion.extract("Employer: River\nEmployer: Cedar\nFrom: a@abc.org\n"
                                 "Reply-To: test@other.org\nNever pay a fee. https://example.org")
        self.assertEqual(set(data["ambiguous"]), {"domain","company"})
        self.assertEqual(data["fields"], {})
        self.assertFalse(data["spans"])

    async def test_preview_and_rejections(self):
        for bad in ["https://example.org", "test@example.org", "Call 123 456 7890", "OTP 1234"]:
            self.assertEqual((await request("/preview", {"company":bad, "title":"Analyst"}))[0],422)
        code, _, body = await request("/preview", {"company":"Orbit Labs", "title":"Research Fellow"})
        self.assertEqual(code, 200)
        self.assertEqual(set(json.loads(body)), {"company", "legal", "title"})

    def test_image_limits_and_isolation(self):
        with patch.object(ingestion, "available", return_value=True), patch.object(
                ingestion.subprocess, "run") as run:
            for invalid in [b"not an image", b"\xff\xd8\xff" + bytes(ingestion.MAX_IMAGE)]:
                with self.assertRaises(ValueError):
                    ingestion.recognize(invalid)
            run.assert_not_called()
            run.return_value.stdout = b"Company: Acme"
            self.assertEqual(ingestion.recognize(b"\xff\xd8\xff"), "Company: Acme")
            self.assertEqual(set(run.call_args.kwargs["env"]), {"TMPDIR"})
            self.assertEqual(run.call_args.args[0], [str(ingestion.HELPER)])

    async def test_unfamiliar_private_boundary(self):
        calls = []
        class Directory(Demo):
            def execute(self, session, provider, employer, role, target, fallback):
                calls.append(request_for(provider, employer, role, target, fallback))
                if provider == "companyenrich":
                    return {"companies":[{"name":"Orbit Labs","domain":"orbitlabs.com"}]}
                if provider == "exa":
                    return {"results":[{"title":"Research Fellow","url":"https://jobs.orbitlabs.com/job/12345"}]}
                return {"data":[], "results":[]}

        events = []
        result = await Investigation(Directory(), events.append).run(
            "Orbit Labs", "Research Fellow", "private.example", "personal@example.org",
            confirmed=public_fields("Orbit Labs","Research Fellow"))
        self.assertEqual(len(calls), 4)
        self.assertNotIn("private.example", str(calls))
        self.assertNotIn("personal@example.org", str(calls))
        self.assertIn("Research Fellow", str(calls))
        self.assertIn("employer", result["unresolved"])
        self.assertIn("vacancy", result["unresolved"])
        self.assertFalse(any(e["provider"] == "firecrawl" for e in events))
        self.assertEqual([e["item"] for e in events if e["stage"]=="evidence_added"], result["evidence"])

    async def test_ambiguous_domain(self):
        class Ambiguous(Demo):
            def execute(self, session, provider, *args):
                if provider == "companyenrich":
                    return {"companies":[{"name":"Orbit", "domain":s} for s in ["orbit.com","orbit.io"]]}
                return {"results":[], "data":[]}
        events = []
        result = await Investigation(Ambiguous(), events.append).run(
            "Orbit", "Artist", confirmed=public_fields("Orbit","Artist"))
        self.assertFalse(any(e["provider"] in ("exa","firecrawl") for e in events))
        self.assertEqual(result["risk"],"Inconclusive")

    def test_job_path_allowlist(self):
        apple = next(e for e in EMPLOYERS if e.brand=="Apple")
        url = "https://jobs.apple.com/en-us/details/123456/industrial-designer"
        self.assertEqual(request_for("firecrawl",apple,"Industrial Designer",url)["body"]["url"],url)
        for bad in [url+"?redirect=https://bad.test", url+"/../x", url.replace(".com/",".com.evil.org/")]:
            with self.assertRaises(Failure):
                request_for("firecrawl",apple,"Industrial Designer",bad)

    async def test_wrong_consent_stops_before_discovery(self):
        with patch.object(Demo, "discover") as discover:
            with self.assertRaises(ValueError):
                await Investigation(Demo(),lambda e:None).run("Acme","Analyst",confirmed={"company":"Other"})
            discover.assert_not_called()

    async def test_live_endpoint_demands_exact_confirmation(self):
        from offercheck.api import create_app
        server = create_app(live=True, ledger=Ledger(Limits(), ":memory:"))
        claim = {"company":"Orbit Labs", "title":"Research Fellow", "mode":"live"}
        with patch("offercheck.api.Live") as client:
            for payload in [claim, dict(claim, confirmed={"company":"Other"})]:
                code, _, _ = await request("/investigate", payload, app=server)
                self.assertEqual(code, 422)
            client.assert_not_called()
            self.assertTrue(json.loads((await request("/health",app=server))[2])["live_available"])

    async def test_ocr_endpoint_content_boundary(self):
        with patch.object(ingestion,"available",return_value=True), patch.object(
                ingestion,"recognize",return_value="Sample") as recognize:
            code, headers, body = await request("/ocr", b"synthetic", mime=b"image/png")
            self.assertEqual((code,json.loads(body)["message"]), (200,"Sample"))
            self.assertEqual(headers[b"cache-control"], b"no-store")
            self.assertEqual((await request("/ocr", b"x", mime=b"image/svg+xml"))[0],415)
            self.assertEqual((await request("/ocr", bytes(ingestion.MAX_IMAGE+1),
                                            mime=b"image/png"))[0],413)
            recognize.assert_called_once()

    def test_inline_location(self):
        fields = ingestion.extract("Offer: Product Designer at Cedar Works in Mumbai.")["fields"]
        self.assertEqual(fields, {"company":"Cedar Works","title":"Product Designer","location":"Mumbai"})
