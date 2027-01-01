"""Live control plane with a fake MCP boundary, no credentials or sockets."""
import asyncio
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from offercheck.api import create_app
from offercheck.assessment import public_fields
from offercheck.providers import ROUTES
from offercheck.usage import Denied, Ledger, Limits
from test_dashboard import request


class Transport:
    def initialize(self):
        self.before_send("initialize")

    def tool(self, name, code):
        self.before_send(name)
        if name == "search":
            return [[p+":"+path, access] for p, (_,path,access) in ROUTES.items()], 1
        return {"status":200,"body":{"companies":[],"data":[],"results":[]}}, 1


def payload(company, n):
    return dict(company=company,title="Analyst",mode="live",request_id=f"{n:032x}",
                message="PrivateMarker",confirmed=public_fields(company,"Analyst"))


class Budget(unittest.IsolatedAsyncioTestCase):
    def server(self, **limits):
        self.ledger = Ledger(Limits(**limits), ":memory:")
        self.addCleanup(self.ledger.db.close)
        return create_app(True, ledger=self.ledger)

    async def run_offer(self, app, offer, expected=200):
        status, _, stream = await request("/investigate",offer,app=app)
        self.assertEqual(status,expected)
        self.assertNotIn("PrivateMarker",stream)
        if status == 200:
            return json.loads(stream.strip().splitlines()[-1][6:])

    @patch("offercheck.providers.Client",Transport)
    async def test_multiple_cases_and_limits(self):
        app = self.server(investigation=2,session=3,application=6)
        first = await self.run_offer(app,payload("Cedar",1))
        self.assertEqual(first["mode"],"live")
        self.assertEqual(first["usage"],dict(attempts=2,confirmed=2,discoveries=2,remaining=1,credits=None,
            reserved=0,session_remaining=1,application_remaining=4,session_limit=3,application_limit=6,
                                             application_attempts=2,application_responses=2,session_attempts=2))
        await self.run_offer(app,payload("Cedar",2),409)
        await self.run_offer(app,payload("Briar",1),409)
        second = await self.run_offer(app,payload("Briar",3))
        self.assertEqual(second["usage"]["attempts"],1)
        self.assertEqual(second["usage"]["remaining"],0)
        await self.run_offer(app,payload("Oak",4),403)
        self.assertFalse(json.loads((await request("/health",app=app))[2])["live_available"])
        self.assertNotIn("Cedar",str(list(self.ledger.db.iterdump())))
        self.assertNotIn("PrivateMarker",str(list(self.ledger.db.iterdump())))

    async def test_no_access_before_consent_and_local_only(self):
        app = self.server()
        with patch("offercheck.providers.Client") as client:
            await self.run_offer(app,dict(payload("Cedar",1),confirmed=None),422)
            await self.run_offer(app,dict(payload("Cedar",1),request_id=None),422)
            await self.run_offer(app,dict(payload("Cedar",1),mode="synthetic"),403)
            result = await self.run_offer(app,dict(company="Microsoft",title="Software Engineer",
                                                    message="Pay a fee.",mode="local"))
            self.assertTrue(result["local_only"])
            self.assertEqual(result["heuristic_points"],40)
            self.assertEqual(set(result["unresolved"]),{"sender","vacancy","payment_policy","employer","registry"})
            client.assert_not_called()

    async def test_offline_and_ambiguous(self):
        app = self.server(investigation=1)
        with patch("offercheck.providers.Client",side_effect=OSError):
            result = await self.run_offer(app,payload("Microsoft",1))
        self.assertTrue(result["local_only"])
        self.assertEqual(result["usage"]["attempts"],0)
        self.assertEqual(self.ledger.remaining(),15)

        class Lost(Transport):
            def tool(self, name, code):
                reply = super().tool(name,code)
                if name=="execute":
                    raise TimeoutError
                return reply
        with patch("offercheck.providers.Client",Lost):
            result = await self.run_offer(app,payload("Cedar",2))
        self.assertTrue(result["local_only"])
        self.assertEqual(result["usage"]["attempts"],1)
        self.assertEqual(result["usage"]["confirmed"],0)
        with patch("offercheck.usage.time.time",return_value=9999999999):
            await self.run_offer(app,payload("Cedar",3),409)
        with patch("offercheck.providers.Client",Transport):
            other = payload("Cedar",4)
            other.update(title="Artist",confirmed=public_fields("Cedar","Artist"))
            blocked = await self.run_offer(app,other)
            self.assertEqual(blocked["usage"]["attempts"],0)

    def test_reserve_cancel_restart_and_rate(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            path = Path(folder)/"ledger"
            limits = Limits(application=4,session=3,investigation=2,concurrency=1,per_minute=2)
            first = Ledger(limits,path)
            permit = first.begin("a",{"company":"Cedar"})
            self.assertEqual(first.remaining(),1)
            with self.assertRaises(Denied):
                first.begin("b",{"company":"Oak"})
            permit.dispatch("exa","execute","sample")
            permit.stop("exa")
            self.assertRaises(Denied,permit.dispatch,"exa","search")
            permit.finish()
            self.assertRaises(Denied,permit.dispatch,"gleif","execute","late")
            self.assertEqual(first.remaining(),2)
            first.db.close()
            second = Ledger(limits,path)
            self.assertEqual(second.remaining(),3)
            self.assertRaises(Denied,second.begin,"a",{"company":"Other"})
            permit = second.begin("b",{"company":"Oak"})
            permit.dispatch("exa","execute","oak")
            permit.complete("exa")
            permit.finish()
            self.assertRaises(Denied,second.begin,"c",{"company":"Pine"})
            second.db.close()
            third = Ledger(limits,path)
            self.assertEqual(third.remaining(),2)
            third.db.close()

    async def test_disconnect_stops_queued_execution(self):
        app = self.server(investigation=1)
        entered, resume = threading.Event(), threading.Event()

        class Waiting(Transport):
            def tool(self, name, code):
                if name=="execute":
                    entered.set()
                    resume.wait(2)
                return super().tool(name,code)

        with patch("offercheck.providers.Client",Waiting):
            task = asyncio.create_task(request("/investigate",payload("Cedar",1),app=app))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait,1))
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertEqual(self.ledger.remaining(),15)
            finally:
                resume.set()
            await asyncio.sleep(.03)
            self.assertEqual(self.ledger.remaining(),15)
            self.assertEqual(self.ledger.db.execute("SELECT sum(active) FROM runs").fetchone()[0],0)

    def test_invalid_limits(self):
        for bad in [dict(concurrency=0),dict(application=-1),dict(investigation=13),dict(session=True)]:
            self.assertRaises(ValueError,Limits,**bad)

    async def test_shared_application_capacity_under_concurrency(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            path = Path(folder)/"ledger"
            limits = Limits(application=3, investigation=2, concurrency=2)
            a, b = Ledger(limits,path), Ledger(limits,path)
            try:
                first, second = await asyncio.gather(
                    asyncio.to_thread(a.begin,"a",{"company":"Cedar"}),
                    asyncio.to_thread(b.begin,"b",{"company":"Oak"}))
                self.assertEqual(first.budget+second.budget,3)
                self.assertEqual(a.remaining(),0)
                for permit in (first,second):
                    for i in range(permit.budget):
                        permit.dispatch(str(i),"execute",permit.key+str(i))
                    self.assertRaises(Denied,permit.dispatch,"extra","execute","extra")
                    permit.finish()
            finally:
                a.db.close()
                b.db.close()
            restarted = Ledger(Limits(),path)
            self.assertEqual(restarted.remaining(),0)
            self.assertEqual(restarted.status()["application_attempts"],3)
            self.assertEqual(restarted.status()["application_responses"],0)
            restarted.db.close()

    async def test_rejected_before_stream_headers_releases_permit(self):
        app = self.server()
        messages = asyncio.Queue()
        messages.put_nowait(dict(type="http.request",body=json.dumps(payload("Cedar",1)).encode()))
        scope = dict(type="http", asgi={"version":"3.0","spec_version":"2.4"},
                     method="POST",path="/investigate",scheme="http",query_string=b"",http_version="1.1",
                     headers=[(b"host",b"127.0.0.1:8000"),(b"x-offercheck",b"1"),
                              (b"content-type",b"application/json")])

        async def disconnected(packet):
            raise OSError

        with patch("offercheck.providers.Client") as client:
            with self.assertRaises(OSError):
                await app(scope,messages.get,disconnected)
            client.assert_not_called()
        self.assertEqual(self.ledger.remaining(),15)
        self.assertEqual(self.ledger.db.execute("SELECT sum(active) FROM runs").fetchone()[0],0)
