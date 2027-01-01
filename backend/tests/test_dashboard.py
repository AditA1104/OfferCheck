"""Exercise actual FastAPI assets and a synthetic investigation without a listener."""
import asyncio
import json
import unittest
from html.parser import HTMLParser

from offercheck.api import create_app


async def request(path, payload=None, *, app=None, mime=b"application/json", host=b"127.0.0.1:8000", origin=None, cookie=None):
    headers = [(b"host", host)]
    if cookie:
        headers.append((b"cookie",cookie))
    if origin:
        headers.append((b"origin",origin))
    data = b""
    if payload is not None:
        headers.extend([(b"content-type", mime), (b"x-offercheck", b"1")])
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    scope = dict(type="http", asgi={"version": "3.0", "spec_version": "2.4"},
                 method="POST" if payload is not None else "GET", path=path, headers=headers,
                 scheme="http", query_string=b"", http_version="1.1")
    inbox = asyncio.Queue()
    inbox.put_nowait({"type": "http.request", "body": data})
    packets = []

    async def send(packet):
        packets.append(packet)

    server = app or create_app(fixtures=True)
    await asyncio.wait_for(server(scope, inbox.get, send), 4)
    return (packets[0]["status"], dict(packets[0]["headers"]),
            b"".join(p.get("body", b"") for p in packets).decode())


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.assets = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                self.ids.append(value)
            if key == "href" and value in ("#how", "#research", "#privacy", "#faq", "#workspace"):
                continue
            if key in ("href", "src"):
                self.assets.append(value)
            if key.startswith("on") or key == "name" and tag in ("input", "textarea"):
                raise AssertionError("Inline handler or native form submission field")


SAMPLE = dict(company="Microsoft", title="Software Engineer", domain="micr0soft.example",
              message="Pay a registration fee of ₹2,500. private-marker", mode="synthetic")


class DashboardTests(unittest.IsolatedAsyncioTestCase):
    async def test_assets(self):
        markup = Markup()
        for path, mime in [("/", b"text/html"), ("/dashboard.css", b"text/css"),
                           ("/dashboard.js", b"text/javascript")]:
            status, headers, body = await request(path)
            self.assertEqual(status, 200)
            self.assertTrue(headers[b"content-type"].startswith(mime))
            for policy in (b"default-src 'none'", b"connect-src 'self'", b"frame-ancestors 'none'"):
                self.assertIn(policy, headers[b"content-security-policy"])
            self.assertEqual(headers[b"referrer-policy"], b"no-referrer")
            if path == "/":
                markup.feed(body)
            for unsafe in ("innerHTML", "document.write", "localStorage", "sessionStorage",
                           "sendBeacon", "@import", "eval("):
                self.assertNotIn(unsafe, body)
        self.assertEqual(markup.assets, ["/dashboard.css", "/dashboard.js"])
        self.assertEqual(len(markup.ids), len(set(markup.ids)))

    async def test_page_links_serve_actual_styles_and_module(self):
        app = create_app()
        _, headers, page = await request("/", app=app)
        markup = Markup()
        markup.feed(page)
        self.assertEqual(markup.assets, ["/dashboard.css", "/dashboard.js"])
        policy = headers[b"content-security-policy"].decode().split("; ")
        self.assertIn("style-src 'self'", policy)
        self.assertIn("script-src 'self'", policy)
        expected = [
            (b"text/css", (":root", ".brand svg", "i svg", "#entry", "@media", ".archive")),
            (b"text/javascript", ("export async function readEvents", "function init()", "/investigate")),
        ]
        for path, (mime, markers) in zip(markup.assets, expected):
            with self.subTest(path=path):
                status, headers, body = await request(path, app=app)
                self.assertEqual(status, 200)
                self.assertEqual(headers[b"content-type"].split(b";")[0], mime)
                self.assertEqual(headers[b"x-content-type-options"], b"nosniff")
                self.assertFalse(body.lstrip().startswith("<"), "HTML returned for " + path)
                for marker in markers:
                    self.assertIn(marker, body)
                if mime == b"text/css":
                    self.assertEqual(body.count("{"), body.count("}"))

    async def test_private_paths_not_routed(self):
        for path in ("/../private-placeholder", "/backend/offercheck/api.py", "/src/", "/openapi.json"):
            self.assertEqual((await request(path))[0], 404)

    async def test_catalog(self):
        _, _, body = await request("/health")
        data = json.loads(body)
        self.assertIn("Microsoft", data["companies"])
        self.assertIn("Software Engineer", data["roles"])
        self.assertFalse(data["live_available"])

    async def test_sample(self):
        status, headers, body = await request("/investigate", SAMPLE)
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        self.assertNotIn("private-marker", body)
        report = json.loads(body.strip().split("\n")[-1][6:])
        self.assertEqual(report["heuristic_points"], 90)
        self.assertEqual(report["mode"], "synthetic")
        self.assertEqual({i["check"] for i in report["evidence"]},
                         {"sender", "message", "employer", "registry", "vacancy_search",
                          "context", "vacancy"})


if __name__ == "__main__":
    # Pipe an in-process response to the JS tests. No files or server sockets.
    print(json.dumps([asyncio.run(request("/investigate", dict(SAMPLE,mode=mode)))[2]
                      for mode in ("synthetic","local")]), end="")
