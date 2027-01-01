"""No provider, filesystem document, or native process access."""
import unittest
from unittest.mock import patch

from build_demo import pages
from offercheck import ingestion
from offercheck.assessment import EMPLOYERS
from offercheck.providers import Demo, candidates, request_for
from offercheck.workflow import Investigation
from test_dashboard import request


class Milestone(unittest.IsolatedAsyncioTestCase):
    async def test_static_cases(self):
        site = {name: html async for name, html in pages()}
        from offercheck.scenarios import SAMPLES
        self.assertEqual(len(site), len(SAMPLES) + 1)
        self.assertIn("A fake offer?", site["index.html"])
        self.assertNotIn("#workspace", site["index.html"])
        for index, label in enumerate(("Critical risk", "Few detected warning signs", "Inconclusive"), 1):
            self.assertIn(label, site[f"case-{index}.html"])
        for page in site.values():
            self.assertIn("Synthetic demonstration", page)
            for marker in ("<script", "<input", "<form", "/investigate", "/extract", "https://"):
                self.assertNotIn(marker, page)

    async def test_archived_advisories(self):
        calls = []
        class Alerts(Demo):
            def execute(self, session, provider, employer, role, target, fallback):
                calls.append(request_for(provider, employer, role, target, fallback))
                if provider == "tavily":
                    return {"results": [
                        {"url":"https://campus.edu/alert", "title":"Microsoft job fee scam 2018"},
                        {"url":"https://public.gov.in/warning", "title":"Microsoft hiring fraud"},
                        {"url":"https://www.microsoft.com/news", "title":"Microsoft recruitment scams"}]}
                return super().execute(session, provider, employer, role, target, fallback)
        result = await Investigation(Alerts(), lambda _: None).run(
            "Microsoft", "Data Analyst", message="Date: 2018-03-11\nPay a fee. Secret-marker")
        leads = [i for i in result["evidence"] if i["check"] == "context"]
        self.assertEqual(len(leads), 3)
        self.assertIn("message year", leads[0]["detail"])
        self.assertIn("payment", leads[0]["detail"])
        self.assertTrue(all(i["state"] == "unverified" for i in leads))
        self.assertEqual(result["heuristic_points"], 40)
        self.assertIn("archived", str(calls))
        for token in ("2018", "Data Analyst", "Secret-marker", "payment"):
            self.assertNotIn(token, str(calls))

    async def test_reject_unrelated_sources(self):
        class Noise(Demo):
            def execute(self, *args):
                if args[1] == "tavily":
                    return {"results":[
                        {"url":"https://campus.edu.fake.example/news", "title":"Microsoft job scam"},
                        {"url":"https://campus.edu/news", "title":"Microsoftware job scam"},
                        {"url":"https://campus.edu/news", "title":"Microsoft computer scam"}]}
                return super().execute(*args)
        result = await Investigation(Noise(), lambda _: None).run("Microsoft", "")
        self.assertIn("No relevant lead", next(i["detail"] for i in result["evidence"] if i["check"]=="context"))

    async def test_claim_conflict(self):
        result = await Investigation(Demo(), lambda _: None).run(
            "Microsoft", "Software Engineer", "microsoft.com", "Role: Data Analyst\nFrom: x@other.example")
        self.assertEqual(result["unresolved"], ["sender", "vacancy"])
        self.assertEqual(result["risk"], "Inconclusive")
        self.assertNotIn("other.example", str(result))

    def test_title_boundaries(self):
        body = {"results":[{"url":"https://apply.careers.microsoft.com/careers/job/123456",
                            "title":title} for title in ("Software Engineering", "Senior Software Engineer",
                                                        "Software Engineer at Microsoft")]}
        self.assertEqual(len(list(candidates(body, EMPLOYERS[0], "Software Engineer"))), 1)

    def test_split_date(self):
        self.assertTrue(ingestion.extract("Issued on ：\n2017-06-03")["historical"])

    async def test_related_names(self):
        from offercheck.assessment import public_fields

        class Directory(Demo):
            def execute(self, session, provider, *args):
                if provider == "companyenrich":
                    return {"companies":[{"name":"Cedar","domain":"cedar.io"},
                                         {"name":"Cedar Ltd","domain":"cedar.org"}]}
                return {"data":[], "results":[]}

        events = []
        await Investigation(Directory(), events.append).run(
            "Cedar", "Artist", confirmed=public_fields("Cedar", "Artist"))
        self.assertFalse(any(event["provider"]=="exa" for event in events))

    def test_ocr_separators(self):
        fields = ingestion.extract("Company ：\n  Cedar\nPosition ： Analyst\nFrom : a @ cedar . example")["fields"]
        self.assertEqual(fields, {"company":"Cedar", "title":"Analyst", "domain":"cedar.example"})

    async def test_pdf_boundary(self):
        async def pdf(data):
            return await request("/pdf", data, mime=b"application/pdf")
        with patch.object(ingestion, "pdf_available", return_value=False):
            self.assertEqual((await pdf(b"%PDF-"))[0], 503)
        with patch.object(ingestion, "pdf_available", return_value=True), patch.object(
                ingestion.subprocess, "run") as run:
            self.assertEqual((await pdf(b"fake"))[0], 422)
            self.assertEqual((await pdf(bytes(ingestion.MAX_IMAGE + 1)))[0], 413)
            run.assert_not_called()
            run.return_value.stdout = b"Company: Cedar"
            status, headers, body = await pdf(b"%PDF-1.7")
            self.assertEqual(status, 200)
            self.assertIn("Cedar", body)
            self.assertEqual(headers[b"cache-control"], b"no-store")
            self.assertEqual(run.call_args.args[0], [str(ingestion.PDF)])
            self.assertEqual(set(run.call_args.kwargs["env"]), {"TMPDIR"})
            run.return_value.stdout = bytes(8001)
            self.assertEqual((await pdf(b"%PDF-1.7"))[0], 422)
