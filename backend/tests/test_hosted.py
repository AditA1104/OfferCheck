"""Offline ASGI smoke test using the production Render factory."""
import json
import unittest
from unittest.mock import patch

from offercheck.hosted import create
from tests.test_dashboard import request


class Hosted(unittest.IsolatedAsyncioTestCase):
    async def test_render(self):
        host=b"offercheck-preview.onrender.com"
        with patch("offercheck.hosted.os") as runtime:
            runtime.environ={"RENDER_EXTERNAL_HOSTNAME":host.decode()}
            app=create()
        async def post(path,data,origin=b"https://"+host):
            status,_,body=await request(path,data,app=app,host=host,origin=origin)
            return status,body
        for path in ("/","/dashboard.js","/dashboard.css","/health"):
            code,headers,body=await request(path,app=app,host=host)
            self.assertEqual(code,200)
            if path=="/":
                self.assertIn("Text is sent to this server",body)
                self.assertNotIn("Processed on this device",body)
                self.assertIn('data-hosted="true"',body)
                self.assertIn('name="referrer" content="same-origin"',body)
                self.assertNotIn('as you type',body)
            if path=="/health":
                state=json.loads(body)
                self.assertTrue(state["hosted"] and state["ready"])
                self.assertFalse(state["live_available"] or state["ocr"] or state["pdf"] or state["usage"])
        data=dict(message="Employer: Juniper Studio\nPosition: Lab Assistant\nPlease pay a registration fee before joining.")
        with patch("offercheck.providers.Client") as client:
            status,body=await post("/extract",data)
            self.assertEqual(status,200)
            fields=json.loads(body)["fields"]
            self.assertEqual(fields["company"],"Juniper Studio")
            data.update(company=fields["company"],title=fields["title"],mode="local")
            status,body=await post("/investigate",data)
            self.assertEqual(status,200)
            result=json.loads(body.strip().splitlines()[-1][6:])
            self.assertTrue(result["hosted"] and result["local_only"])
            self.assertGreaterEqual(result["heuristic_points"],40)
            for mode in ("live","synthetic"):
                self.assertEqual((await post("/investigate",dict(data,mode=mode)))[0],403)
            self.assertEqual((await post("/extract",{},b"https://untrusted.invalid"))[0],403)
            self.assertEqual((await post("/ocr",{}))[0],404)
            client.assert_not_called()


class Smoke(unittest.TestCase):
    def test_disabled_pilot_only(self):
        import asyncio
        import pilot_smoke

        host=pilot_smoke.HOST.encode()
        from offercheck.api import create_app
        app=create_app(
            hosted_host=host.decode(),pilot_reason="database_checked")
        paths=[]
        def local(path,mime,data=None):
            paths.append(path)
            if path=="/investigate":
                self.assertEqual(data["mode"],"local")
            status,headers,body=asyncio.run(request(path,data,app=app,host=host,origin=b"https://"+host))
            self.assertEqual(status,200)
            self.assertTrue(headers[b"content-type"].decode().startswith(mime))
            return body
        with patch.object(pilot_smoke,"fetch",local),patch("builtins.print"):
            pilot_smoke.check()
        self.assertEqual(paths,["/health","/","/dashboard.css","/dashboard.js","/extract","/investigate"])
        with patch.object(pilot_smoke,"fetch",return_value=json.dumps(
                dict(ready=True,hosted=True,pilot=True,live_available=False))) as fetch:
            with self.assertRaises(ValueError):
                pilot_smoke.check()
            fetch.assert_called_once_with("/health","application/json")
