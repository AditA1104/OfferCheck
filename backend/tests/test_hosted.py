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
