"""Offline dialect fixture. This exercises the real accounting statements except the PG row lock."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import asyncio
import hashlib
import time
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import unittest
from unittest.mock import patch

from offercheck.api import create_app
from offercheck.pilot import Pilot, configure, postgres
from offercheck.providers import ROUTES
from offercheck.usage import Limits, Denied
from tests.test_dashboard import request, SAMPLE


class Store:
    def __init__(self):
        self.db=sqlite3.connect(":memory:",check_same_thread=False)
        sql=(Path(__file__).parents[1]/"pilot.sql").read_text()
        self.db.executescript("BEGIN; CREATE TABLE policy "+sql.split("CREATE TABLE policy ",1)[1])

        self.lock=threading.Lock()
        self.now=1000
        self.down=False

    @contextmanager
    def connect(self):
        with self.lock,self.db:
            if self.down:
                raise OSError
            self.db.execute("BEGIN IMMEDIATE")
            yield self

    def execute(self,sql,args):
        if "FOR UPDATE" in sql:
            assert sql.endswith("WHERE id=1 AND key_tag=%s FOR UPDATE")
            self.assert_lock=True
            return self.db.execute("SELECT ceiling,trial,enabled,expires,? FROM policy WHERE id=1 AND key_tag=?",(self.now,*args))
        return self.db.execute(sql.replace("%s","?"),args)


class Cases(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store=Store()
        self.addCleanup(self.store.db.close)
        self.code=secrets.token_hex(24)
        self.pilot=Pilot(self.store.connect,secrets.token_bytes(32),
            Limits(investigation=5,session=6,application=10,concurrency=2),
            (hashlib.sha256(self.code.encode()).hexdigest(),))

        self.store.db.execute("INSERT INTO policy VALUES(1,10,6,1,9999,?)",(self.pilot.tag,))
        self.store.db.commit()

    def test_single_admission_survives_cancellation_and_restart(self):
        def restart():
            return Pilot(self.store.connect,self.pilot.key,self.pilot.limits,
                         self.pilot.invites,cutoff=int(time.time())+600,stage="invite")
        pilot=restart()
        visitor=pilot.identify("",self.code)[0]
        self.assertEqual(visitor.status()["availability"],"paused")
        self.store.db.execute("UPDATE policy SET trial=0")
        self.store.db.commit()
        guest=pilot.anonymous()[0]
        self.assertEqual(guest.status()["availability"],"invite_required")
        with self.assertRaises(Denied):
            guest.begin("a",{},1)
        permit=visitor.begin("b",{},1)
        permit.dispatch("Exa","search")
        with self.assertRaises(Denied):
            permit.dispatch("GLEIF","search")
        permit.finish()
        self.store.now+=120
        other=restart().identify("",self.code)[0]
        self.assertEqual(other.status()["availability"],"spent")
        with self.assertRaises(Denied):
            other.begin("c",{"company":"Example"},1)

    def test_concurrent_invite_sessions_share_one_admission(self):
        self.store.db.execute("UPDATE policy SET trial=0")
        self.store.db.commit()
        def attempt(i):
            pilot=Pilot(self.store.connect,self.pilot.key,self.pilot.limits,
                        self.pilot.invites,cutoff=int(time.time())+600,stage="invite")
            try:
                return pilot.identify("",self.code)[0].begin(str(i),{"company":str(i)},1)
            except Denied:
                return None
        with ThreadPoolExecutor(8) as workers:
            admitted=list(filter(None,workers.map(attempt,range(8))))
        self.assertEqual(len(admitted),1)
        admitted[0].finish()

    def test_public_stage_needs_completed_invite_and_bounds_discovery(self):
        public=Pilot(self.store.connect,self.pilot.key,self.pilot.limits,
                     cutoff=int(time.time())+600,stage="limited")
        def trial(n):
            self.store.db.execute("UPDATE policy SET trial=?",(n,))
            self.store.db.commit()
        trial(1)
        self.assertEqual(public.anonymous()[0].status()["availability"],"paused")
        trial(0)
        invite=self.pilot.identify("",self.code)[0].begin("first",{},1)
        invite.dispatch("Exa","execute","test")
        invite.complete("Exa")
        invite.finish()
        self.store.now+=120
        self.assertEqual(public.anonymous()[0].status()["availability"],"paused")
        trial(1)
        run=public.anonymous()[0].begin("second",{"company":"Example"},5)
        self.assertEqual(run.budget,1)
        run.dispatch("Exa","search")
        run.finish()
        self.store.now+=120
        self.assertEqual(public.anonymous()[0].status()["remaining"],0)

    def test_driver_connection_contract(self):
        from types import SimpleNamespace
        def connect(**params):
            self.assertEqual(params["user"],"offercheck_runtime")
            self.assertEqual(params["dbname"],expected_db)
            self.assertEqual(params["sslmode"],"verify-full")
            self.assertEqual(params["gssencmode"],"disable")
            self.assertTrue(params["sslrootcert"])
            self.assertNotIn("conninfo",params)
            return True
        driver=SimpleNamespace(__version__="3.3.3",pq=SimpleNamespace(__impl__="binary"),connect=connect)
        with patch.dict("sys.modules",{"psycopg":driver}):
            host="dpg-fixture.oregon-postgres.render.com"
            expected_db="offercheck"
            self.assertTrue(postgres(host,secrets.token_hex())())
            expected_db="offercheck_db_123"
            self.assertTrue(postgres(host,secrets.token_hex(),expected_db)())
            for name in ("","db host=localhost","db?sslmode=disable","a"*64):
                with self.assertRaises(ValueError):
                    postgres(host,secrets.token_hex(),name)
            for invalid in ("localhost",host+":5432",host+"?sslmode=disable",host+".invalid"):
                with self.assertRaises(ValueError):
                    postgres(invalid,secrets.token_hex())
            driver.__version__="other"
            with self.assertRaises(ValueError):
                postgres(host,secrets.token_hex())

    def test_missing_or_expired_credits_skip_provider_configuration(self):
        env={"HOSTED_RESEARCH":"on","FREE_ONLY_CONFIRMED":"yes"}
        with patch("offercheck.mcp.configured") as configured:
            self.assertIsNone(configure(env))
            env["CREDITS_EXPIRE_AT"]=str(int(time.time())-1)
            self.assertIsNone(configure(env))
            configured.assert_not_called()

    def test_key_change_cannot_reset_scope(self):
        other=Pilot(self.store.connect,secrets.token_bytes(32),self.pilot.limits)
        with self.assertRaises(sqlite3.Error):
            other.anonymous()[0].status()

    def test_parallel_trial_and_global(self):
        def enter(n):
            visitor,_=self.pilot.anonymous()
            try:
                return visitor.begin(str(n),dict(company=str(n)),5)
            except Denied:
                return None
        with ThreadPoolExecutor(8) as workers:
            permits=list(filter(None,workers.map(enter,range(10))))
        self.assertTrue(self.store.assert_lock)
        self.assertEqual(sorted(p.budget for p in permits),[1,5])
        for permit in permits:
            for i in range(permit.budget):
                permit.dispatch("exa","execute",secrets.token_hex(32))
                permit.complete("exa")
            permit.finish()
        self.assertIsNone(enter(11))
        invited,token=self.pilot.identify("",self.code)
        self.assertEqual(invited.status()["remaining"],4)
        permit=invited.begin("invite",{"company":"Public"},4)
        self.assertEqual(permit.budget,4)
        permit.dispatch("exa","execute","opaque")
        permit.complete("exa")
        permit.finish()
        again,_=self.pilot.identify(token)
        self.assertEqual(again.status()["availability"],"rate")
        self.store.now+=61
        self.assertEqual(again.status()["remaining"],3)
        with self.assertRaises(Denied):
            self.pilot.identify(token+"x")

    def test_ambiguous_and_stop(self):
        visitor,token=self.pilot.anonymous()
        permit=visitor.begin("one",{"company":"Studio"},1)
        permit.dispatch("exa","execute","fingerprint")
        self.assertEqual(permit.finish()["attempts"],1)
        self.store.now+=61
        self.assertEqual(self.pilot.identify(token)[0].status()["remaining"],0)
        second,_=self.pilot.anonymous()
        for key,company in [("one","Other"),("two","  STUDIO  ")]:
            with self.assertRaises(Denied):
                second.begin(key,dict(company=company),1)
        permit=second.begin("three",{"company":"Different"},1)
        with self.assertRaises(Denied):
            permit.dispatch("exa","execute","fingerprint")
        self.store.db.execute("UPDATE policy SET enabled=0")
        self.store.db.commit()
        with self.assertRaises(Denied):
            permit.dispatch("exa","execute","new")
        self.assertEqual(permit.finish()["availability"],"paused")
        self.assertNotIn("Studio",str(list(self.store.db.iterdump())))

    def test_failure_and_cancellation(self):
        visitor,_=self.pilot.anonymous()
        permit=visitor.begin("one",{"company":"Oak"},2)
        self.store.down=True
        with self.assertRaises(sqlite3.Error):
            permit.dispatch("exa","execute","one")
        self.store.down=False
        permit.stop("exa")
        with self.assertRaises(Denied):
            permit.dispatch("exa","execute","two")
        self.assertEqual(permit.finish()["attempts"],0)
        with self.assertRaises(Denied):
            permit.dispatch("gleif","execute","three")
        self.store.now=10000
        self.assertEqual(visitor.status()["availability"],"paused")
        self.assertIsNone(configure({"HOSTED_RESEARCH":"on"}))

    def test_tiny_budget_and_trial_restart(self):
        visitor,token=self.pilot.anonymous()
        permit=visitor.begin("first",dict(company="Test"),1)
        self.assertEqual(permit.budget,1)
        permit.dispatch("exa","execute","a")
        with self.assertRaises(Denied):
            permit.dispatch("gleif","execute","b")
        self.store.down=True
        with self.assertRaises(sqlite3.Error):
            permit.finish()
        self.store.down=False
        fresh=Pilot(self.store.connect,self.pilot.key,self.pilot.limits)
        self.assertEqual(fresh.identify(token)[0].status()["remaining"],0)
        self.assertEqual(fresh.anonymous()[0].status()["application_remaining"],9)
        with self.assertRaises(Denied):
            fresh.anonymous()[0].begin("second",dict(company="Test"),1)

    async def test_adaptive_listing(self):
        from offercheck.workflow import Investigation
        from offercheck.providers import Demo
        result=await Investigation(Demo(),lambda e:None,budget=2).run("Microsoft","Software Engineer")
        self.assertEqual([t["provider"] for t in result["trace"]],["exa","firecrawl"])

    async def test_cancel_during_commit(self):
        from offercheck.api import admit,Offer
        visitor,_=self.pilot.anonymous()
        entered=threading.Event()
        resume=threading.Event()
        begin=visitor.begin
        def slow(*args):
            permit=begin(*args)
            entered.set()
            resume.wait(2)
            return permit
        visitor.begin=slow
        offer=Offer(company="Studio",request_id="a"*32,approved_limit=2)
        task=asyncio.create_task(admit(visitor,offer,{"company":"Studio"}))
        self.assertTrue(await asyncio.to_thread(entered.wait,2))
        task.cancel()
        resume.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(self.store.db.execute("SELECT held,active FROM runs").fetchone(),(0,0))

    def test_operator_and_credit_expiry(self):
        self.pilot.cutoff=1001
        visitor,_=self.pilot.anonymous()
        permit=visitor.begin("one",{"company":"Studio"},1)
        self.store.now=1001
        for stage in ("initialize","notifications/initialized","search","execute"):
            with self.assertRaises(Denied):
                permit.dispatch("exa",stage,"fixture")
        self.assertEqual(permit.finish()["attempts"],0)
        self.assertEqual(visitor.status()["availability"],"paused")

    async def test_database_only_startup(self):
        from offercheck.hosted import create
        host=b"pilot.onrender.com"
        with patch("offercheck.hosted.os") as runtime, patch("offercheck.mcp.configured") as configured, \
                patch("offercheck.pilot.postgres",return_value=self.store.connect):
            runtime.environ=dict(RENDER_EXTERNAL_HOSTNAME=host.decode(),HOSTED_RESEARCH="check",
                VISITOR_SIGNING_KEY=self.pilot.key.hex(),CASE_EXECUTIONS="5",GLOBAL_EXECUTIONS="10",
                INVITE_EXECUTIONS="6",PILOT_DATABASE_HOST="fixture",PILOT_DATABASE_PASSWORD=secrets.token_hex())
            for down,reason in ((False,"database_checked"),(True,"ledger_persistence")):
                self.store.down=down
                app=create()
                state=json.loads((await request("/health",app=app,host=host))[2])
                self.assertFalse(state["pilot"] or state["live_available"])
                self.assertEqual(state["availability"],reason)
                self.assertEqual((await request("/investigate",dict(SAMPLE,mode="live"),app=app,
                    host=host,origin=b"https://"+host))[0],403)
            configured.assert_not_called()

    async def test_expired_window_keeps_hosted_rules(self):
        from offercheck.hosted import create
        host=b"pilot.onrender.com"
        with patch("offercheck.hosted.os") as runtime, patch("offercheck.mcp.configured") as configured:
            runtime.environ=dict(RENDER_EXTERNAL_HOSTNAME=host.decode(),HOSTED_RESEARCH="on",
                                 FREE_ONLY_CONFIRMED="yes",CREDITS_EXPIRE_AT="1")
            app=create()
            state=json.loads((await request("/health",app=app,host=host))[2])
            self.assertEqual(state["availability"],"expired")
            self.assertFalse(state["pilot"] or state["live_available"])
            for mode,expected in (("local",200),("live",403)):
                reply=await request("/investigate",dict(SAMPLE,mode=mode),app=app,host=host,
                                    origin=b"https://"+host)
                self.assertEqual(reply[0],expected)
            configured.assert_not_called()

    async def test_factory_billing_gate(self):
        from offercheck.hosted import create
        host=b"pilot.onrender.com"
        with patch("offercheck.hosted.os") as runtime, patch("offercheck.mcp.configured") as configured:
            runtime.environ={"RENDER_EXTERNAL_HOSTNAME":host.decode(),"HOSTED_RESEARCH":"on"}
            app=create()
            configured.assert_not_called()
            info=json.loads((await request("/health",app=app,host=host))[2])
            self.assertEqual(info["availability"],"billing")
            self.assertFalse(info["pilot"])
            runtime.environ.update(FREE_ONLY_CONFIRMED="yes",VISITOR_SIGNING_KEY=self.pilot.key.hex(),
                CASE_EXECUTIONS="5",GLOBAL_EXECUTIONS="10",INVITE_EXECUTIONS="6",PILOT_DATABASE_HOST="fixture",PILOT_DATABASE_PASSWORD=secrets.token_hex(16),
                CREDITS_EXPIRE_AT=str(int(time.time())+600),INVITE_DIGESTS=self.pilot.invites[0])
            configured.return_value=True
            for bad in ({"INVITE_DIGESTS":""},{"PILOT_STAGE":"limited"},
                        {"PILOT_STAGE":"unknown"},{"CASE_EXECUTIONS":"6"}):
                self.assertIsNone(configure({**runtime.environ,**bad}))
            with patch("offercheck.pilot.postgres",return_value=self.store.connect):
                app=create()
            info=json.loads((await request("/health",app=app,host=host))[2])
            self.assertTrue(info["pilot"])
            self.assertFalse(info["live_available"])
            page=(await request("/",app=app,host=host))[2]
            self.assertIn("optional live research",page)
            self.assertNotIn("Public research is disabled here",page)
            self.assertNotIn("The message, file, sender, reference and personal location stay local.",page)
            self.assertNotIn("Apple on-device",page)

    async def test_hosted_routes(self):
        host=b"pilot.onrender.com"
        app=create_app(hosted_host=host.decode(),pilot=self.pilot)
        async def post(path,data,cookie=None):
            return await request(path,data,app=app,host=host,origin=b"https://"+host,cookie=cookie)
        self.assertEqual((await post("/access",dict(code="invalid")))[0],403)
        status,headers,body=await post("/access",{})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["usage"]["remaining"],5)
        cookie=headers[b"set-cookie"].split(b";")[0]
        self.assertTrue(json.loads(body)["verify_cookie"])
        self.assertEqual((await post("/access",dict(verify="trial")))[0],403)
        self.assertEqual((await post("/access",dict(verify="trial"),cookie))[0],204)
        self.assertEqual((await post("/access",dict(verify="invitation"),cookie))[0],403)
        self.assertNotIn(b"set-cookie",(await post("/access",{},cookie))[1])
        self.assertIn(b"HttpOnly",headers[b"set-cookie"])
        self.assertIn(b"Secure",headers[b"set-cookie"])
        data=dict(SAMPLE,mode="live",request_id=secrets.token_hex(16),approved_limit=5)
        data["confirmed"]=json.loads((await post("/preview",data))[2])
        self.assertEqual((await post("/investigate",data))[0],403)
        self.assertEqual((await post("/investigate",dict(data,confirmed={}),cookie))[0],422)
        sent=[]
        class Fixture:
            def initialize(self):
                self.before_send("initialize")
                self.before_send("notifications/initialized")

            def tool(self,name,code):
                self.before_send(name)
                if name=="search":
                    return [[p+":"+route,auth] for p,(_,route,auth) in ROUTES.items()],1
                # Decode only the JSON object in the fixed template. No eval or network.
                payload=json.loads(code.split("produck.call(")[1].split(");")[0])
                sent.append(payload)
                provider=payload["route_id"].split(":")[0]
                if provider=="gleif":
                    raise TimeoutError
                url="https://apply.careers.microsoft.com/careers/job/00000000"
                body={"companyenrich":{"companies":[]},"tavily":{"results":[]},
                      "exa":{"results":[dict(url=url,title="Software Engineer at Microsoft")]},
                      "firecrawl":{"success":True,"data":{"markdown":"# Software Engineer",
                                   "metadata":{"statusCode":200,"sourceURL":url}}}}[provider]
                return {"status":200,"body":body},1
        with patch("offercheck.providers.Client",Fixture):
            status,_,body=await post("/investigate",data,cookie)
        self.assertEqual(status,200)
        report=json.loads(body.strip().splitlines()[-1][6:])
        self.assertTrue(report["hosted"])
        self.assertEqual(report["usage"]["attempts"],5)
        self.assertEqual(report["usage"]["confirmed"],4)
        self.assertEqual({t["provider"] for t in report["trace"]},set(ROUTES))
        self.assertEqual(len(sent),5)
        for private in ["private-marker",SAMPLE["domain"],cookie.decode(),"2,500"]:
            self.assertNotIn(private,json.dumps(sent))
        self.assertTrue(any(t["status"]=="timeout" for t in report["trace"]))
        self.assertNotIn("private-marker",str(list(self.store.db.iterdump())))
        self.assertEqual((await post("/investigate",data,cookie))[0],409)
        self.store.down=True
        self.assertEqual((await post("/access",{}))[0],503)
        self.assertEqual((await post("/investigate",data,cookie))[0],503)
        self.assertEqual((await post("/investigate",dict(SAMPLE,mode="local")))[0],200)
