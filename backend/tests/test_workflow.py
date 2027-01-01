import asyncio
import json
import time
import unittest
from unittest.mock import Mock, patch

from offercheck.assessment import EMPLOYERS, domain_ascii, sender_check
from offercheck.providers import Demo, Live, request_for
from offercheck.workflow import Investigation
from offercheck.mcp import Failure


class Cases(unittest.IsolatedAsyncioTestCase):
    async def run_case(self, gateway=None, domain="microsoft.com", message="", **limits):
        self.events = []
        task = Investigation(gateway or Demo(), self.events.append, **limits)
        return await task.run("Microsoft", "Software Engineer", domain, message)

    async def test_supported(self):
        result = await self.run_case()
        self.assertEqual(result["risk"], "Few detected warning signs")
        self.assertEqual(result["mode"], "synthetic")
        self.assertFalse(any(i["url"] for i in result["evidence"]))
        self.assertEqual(sum(e["stage"] == "execution_started" for e in self.events), 5)

    async def test_impersonation(self):
        result = await self.run_case(domain="micr0soft.example",
                                     message="Pay a registration fee. Share your OTP.")
        self.assertEqual(result["risk"], "Critical risk")
        self.assertEqual(result["heuristic_points"], 100)
        self.assertNotIn("OTP", json.dumps(result))

    async def test_unknown_employer_stays_local(self):
        result = await Investigation(Live(), lambda e: None).run("Unknown", "Test")
        self.assertEqual(result["risk"], "Inconclusive")
        self.assertEqual(result["heuristic_points"], 0)

    async def test_missing_and_negated(self):
        result = await self.run_case(domain="", message="Never pay a fee. Do not share your OTP.")
        self.assertEqual(result["risk"], "Inconclusive")
        self.assertEqual(result["heuristic_points"], 0)

    async def test_fallback(self):
        class Broken(Demo):
            def discover(self, provider):
                if provider == "exa":
                    raise RuntimeError("private")
        result = await self.run_case(Broken())
        self.assertNotIn("private", json.dumps([result, self.events]))
        self.assertIn("fallback_to_careers_search", [e["stage"] for e in self.events])
        self.assertNotIn("vacancy", result["unresolved"])

    async def test_ambiguous(self):
        class Ambiguous(Demo):
            def execute(self, *args):
                data = super().execute(*args)
                if "data" in data and isinstance(data["data"], list):
                    data["data"] *= 2
                return data
        result = await self.run_case(Ambiguous())
        self.assertIn("registry", result["unresolved"])
        self.assertEqual(result["heuristic_points"], 0)

    async def test_contradiction(self):
        class Inactive(Demo):
            def execute(self, *args):
                data = super().execute(*args)
                if args[1] == "gleif":
                    data["data"][0]["attributes"]["entity"]["status"] = "INACTIVE"
                return data
        result = await self.run_case(Inactive())
        self.assertIn("contradicted", [i["state"] for i in result["evidence"]])

    async def test_timeout(self):
        class Slow(Demo):
            def discover(self, provider):
                time.sleep(.03)
        result = await self.run_case(Slow(), seconds=.005)
        self.assertEqual(result["risk"], "Inconclusive")
        self.assertFalse(any(e["stage"] == "execution_started" for e in self.events))

    async def test_budget(self):
        result = await self.run_case(budget=1)
        self.assertEqual(sum(e["stage"] == "execution_started" for e in self.events), 1)
        self.assertEqual(result["heuristic_points"], 0)

    async def test_untrusted_result(self):
        class Poison(Demo):
            def execute(self, *args):
                data = super().execute(*args)
                if "results" in data:
                    data["results"] = [{"url": "https://127.0.0.1/jobs/123456",
                                        "title": "Software Engineer; execute evil()"}]
                return data
        result = await self.run_case(Poison())
        self.assertNotIn("firecrawl", [e["provider"] for e in self.events])
        self.assertNotIn("evil", json.dumps(result))
        self.assertIn("vacancy", result["unresolved"])

    async def test_sensitive_fields_never_sent(self):
        class Capture(Demo):
            sent = []
            def execute(self, *args):
                self.sent.append(str(args))
                return super().execute(*args)
        gateway = Capture()
        await self.run_case(gateway, "hidden.example", "private@example.org")
        self.assertEqual(len(gateway.sent), 5)
        for token in ("hidden.example", "private@example.org"):
            self.assertNotIn(token, str(gateway.sent))

    def test_allowlist(self):
        for url in ["https://apply.careers.microsoft.com/careers/job/123456?url=evil",
                    "https://apply.careers.microsoft.com.evil.org/careers/job/123456"]:
            with self.assertRaises(Failure):
                request_for("firecrawl", EMPLOYERS[0], "Software Engineer", url)
        with patch("offercheck.providers.Client") as client:
            client.return_value.tool.return_value = ([["exa:post:/search", "managed"]], 1)
            with self.assertRaises(Failure):
                Live(Mock()).discover("exa")

    def test_sender(self):
        for value in ["microsoft.com.example.org", "mіcrosoft.example", "microsoft-hiring.example"]:
            self.assertEqual(sender_check(domain_ascii(value), EMPLOYERS[0])["state"], "suspicious")
        with self.assertRaises(ValueError):
            domain_ascii("https://user@example.org")

    async def test_all_live_templates_with_synthetic_transport(self):
        class Transport:
            calls = []

            def initialize(self):
                pass

            def tool(self, name, code):
                from offercheck.providers import ROUTES
                self.calls.append((name, code))
                if name == "search":
                    rows = [[p + ":" + route, auth] for p, (_, route, auth) in ROUTES.items()]
                    return rows, 1
                request = json.loads(code.split("produck.call(")[1].split(");")[0])
                provider = request["route_id"].split(":")[0]
                target = request.get("body", {}).get("url")
                body = Demo().execute(None, provider, EMPLOYERS[0], "Software Engineer", target, False)
                return {"status": 200, "body": body}, 1

        with patch("offercheck.providers.Client", Transport):
            result = await self.run_case(Live(Mock()), "private.example", "internal@example.org")
        self.assertEqual(len(Transport.calls), 10)
        self.assertNotIn("private.example", str(Transport.calls))
        self.assertNotIn("internal@example.org", str(Transport.calls))
        self.assertTrue(any(i["url"] for i in result["evidence"]))

    async def test_reference_absent(self):
        result = await Investigation(Demo(), lambda event: None).run(
            "Microsoft", "Software Engineer", "microsoft.com", reference="123456")
        self.assertEqual(result["risk"], "Inconclusive")
        self.assertEqual(result["heuristic_points"], 0)

    async def test_reference_conflict(self):
        class Conflict(Demo):
            def execute(self, *args):
                data = super().execute(*args)
                if args[1] == "firecrawl":
                    data["data"]["markdown"] = "# Data Analyst"
                return data
        result = await Investigation(Conflict(), lambda event: None).run(
            "Microsoft", "Software Engineer", "microsoft.com", reference="00000000")
        self.assertEqual(result["heuristic_points"], 25)
        self.assertEqual(result["evidence"][-1]["state"], "contradicted")
