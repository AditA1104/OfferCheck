"""In-process ASGI requests, no HTTP client library or listener required."""
import asyncio
import json
import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("fastapi"), "FastAPI installation pending")
class HttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from offercheck.api import create_app
        self.app = create_app()

    async def post(self, body, origin=None):
        headers = [(b"host", b"127.0.0.1:8000"), (b"content-type", b"application/json"),
                   (b"x-offercheck", b"1")]
        if origin:
            headers.append((b"origin", origin))
        scope = dict(type="http", asgi={"version": "3.0", "spec_version": "2.4"},
                     method="POST", path="/investigate", headers=headers,
                     scheme="http", query_string=b"", http_version="1.1")
        inbox = asyncio.Queue()
        inbox.put_nowait({"type": "http.request", "body": json.dumps(body).encode()})
        sent = []

        async def send(packet):
            sent.append(packet)

        await asyncio.wait_for(self.app(scope, inbox.get, send), 3)
        return sent[0]["status"], b"".join(p.get("body", b"") for p in sent)

    async def test_stream(self):
        code, body = await self.post(dict(company="Microsoft", title="Software Engineer"))
        self.assertEqual(code, 200)
        events = [json.loads(line[6:]) for line in body.splitlines() if line]
        self.assertEqual(events[-1]["stage"], "report")
        self.assertTrue(all(e["mode"] == "local" for e in events))

    async def test_validation(self):
        for bad in ({"url": "private"}, {"title": 123}):
            code, body = await self.post({"company": "Microsoft", "title": "test", **bad})
            self.assertEqual(code, 422)
            self.assertNotIn(b"private", body)

    async def test_optional_invalid_domain_is_local_only(self):
        code, body = await self.post(dict(company="Lake",title="",domain="me@private.example"))
        self.assertEqual(code,200)
        self.assertNotIn(b"private.example",body)
        self.assertIn(b"sender domain",body)

    async def test_boundaries(self):
        self.assertEqual((await self.post({}, b"https://external.example"))[0], 403)
        self.assertEqual((await self.post({"message": "x" * 33000}))[0], 413)
        self.assertEqual((await self.post(dict(company="Microsoft", title="test",
                                               mode="live")))[0], 403)
