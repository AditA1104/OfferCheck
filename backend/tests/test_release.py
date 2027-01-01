"""Synthetic release checks with an isolated ledger and no network."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from offercheck.api import create_app
from offercheck.assessment import research_fields
from offercheck.usage import Denied, Ledger, Limits, ledger_error
from test_dashboard import request
from test_usage import Transport


class Release(unittest.IsolatedAsyncioTestCase):
    def test_upgrade_and_reopen(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            db = Path(folder)/"synthetic.sqlite"
            old = sqlite3.connect(db)
            old.executescript("""
                CREATE TABLE calls (run TEXT, provider TEXT, stage TEXT, fingerprint TEXT,
                    done INTEGER DEFAULT 0, PRIMARY KEY(run,provider,stage));
                CREATE TABLE runs (id TEXT PRIMARY KEY,scope TEXT,session TEXT,started REAL,held INTEGER,active INTEGER);
                INSERT INTO runs VALUES('old','scope','prior',0,0,0);
                INSERT INTO calls VALUES('old','exa','execute','pending',0);
                INSERT INTO calls VALUES('old','gleif','execute','completed',1);
                CREATE TABLE policy(id INTEGER PRIMARY KEY,ceiling INTEGER);
                INSERT INTO policy VALUES(1,4);
            """)
            old.close()
            limits=Limits(application=90,session=60)
            ledger=Ledger(limits,db)
            self.assertEqual(ledger.remaining(),2)
            permit=ledger.begin("new",{"company":"Lake Lab"})
            self.assertRaises(Denied,permit.dispatch,"exa","execute","pending")
            for i in range(2):
                permit.dispatch("exa","search")
                permit.dispatch("exa","execute",str(i))
                if i==0:
                    permit.complete("exa")
                    self.assertRaises(Denied,permit.dispatch,"exa","execute",str(i))
            usage=permit.finish()
            self.assertEqual((usage["attempts"],usage["confirmed"],usage["discoveries"]),(2,1,2))
            self.assertEqual(usage["application_remaining"],0)
            self.assertEqual(usage["session_remaining"],58)
            ledger.db.close()
            reopened=Ledger(limits,db,approve_ceiling=True)
            self.assertEqual(reopened.status()["application_remaining"],86)
            self.assertEqual(reopened.status()["application_responses"],2)
            self.assertEqual(reopened.status()["application_attempts"],4)
            reopened.db.close()

    async def test_lock_and_error_categories(self):
        self.assertEqual(ledger_error(sqlite3.IntegrityError()),"ledger_accounting")
        self.assertEqual(ledger_error(OSError()),"ledger_persistence")
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            db=Path(folder)/"synthetic.sqlite"
            ledger=Ledger(Limits(),db)
            other=sqlite3.connect(db)
            try:
                other.execute("BEGIN EXCLUSIVE")
                ledger.db.execute("PRAGMA busy_timeout=5")
                health=json.loads((await request("/health",app=create_app(True,ledger=ledger)))[2])
                self.assertEqual(health["availability"],"ledger_locked")
                self.assertIsNone(health["usage"])
            finally:
                other.close()
                ledger.db.close()

    async def test_scope_precedence(self):
        text=("Course: CS50x\nThis is education, NOT employment or an internship. "
              "Students may discuss recruitment, jobs, salary, and hiring. "
              "Course materials are free. A verified certificate is optional and paid.")
        app=create_app(contextual=True)
        with patch("offercheck.context.model_rows",return_value=[
                {"kind":"employment","quote":"internship"},{"kind":"title","quote":"Students"}]):
            extracted=json.loads((await request("/extract",{"message":text},app=app))[2])
        self.assertNotIn("employment",extracted["fields"])
        self.assertNotIn("title",extracted["fields"])
        self.assertEqual(extracted["opportunity"]["kind"],"Standalone educational course")
        payload=dict(company="Harvard University",title="",message=text,mode="local")
        stream=(await request("/investigate",payload,app=app))[2]
        report=json.loads(stream.strip().splitlines()[-1][6:])
        self.assertEqual(report["opportunity"],extracted["opportunity"]["kind"])
        self.assertFalse({"vacancy","fees","conditional","compensation","sender"} & set(report["objectives"]))
        self.assertEqual(report["heuristic_points"],0)

    async def test_partial_trace_and_headline(self):
        class Fixture(Transport):
            searches=0
            def tool(self,name,code):
                response=super().tool(name,code)
                if name=="execute" and "exa:post:/search" in code:
                    Fixture.searches+=1
                    if Fixture.searches==2:
                        raise TimeoutError
                    return {"status":200,"body":{"results":[dict(
                        title="River Lab internship",url="https://careers.microsoft.com/students/river",
                        text="Microsoft offers River Lab. River Lab is an internship.")] }},1
                return response
        ledger=Ledger(Limits(),":memory:")
        self.addCleanup(ledger.db.close)
        text="Program: River Lab\nInternship. Duration: 12 weeks."
        payload=dict(company="Microsoft",title="",message=text,mode="live",request_id="b"*32,
                     confirmed=research_fields("Microsoft","",text,False))
        with patch("offercheck.providers.Client",Fixture):
            stream=(await request("/investigate",payload,app=create_app(True,ledger=ledger)))[2]
        events=[json.loads(line[6:]) for line in stream.splitlines() if line]
        report=events[-1]
        trace=[t for t in report["trace"] if t["provider"]=="exa"]
        self.assertEqual([t["status"] for t in trace],["valid response","timeout"])
        self.assertIn("evidence",report["diagnostics"]["exa"])
        self.assertIn("timeout",report["diagnostics"]["exa"])
        self.assertEqual(report["headline"],"Program supported · Application route unverified")
        self.assertEqual(report["usage"]["attempts"],report["usage"]["confirmed"]+1)
        self.assertEqual([e["attempt"] for e in events if e["stage"]=="discovery_started"],
                         [t["attempt"] for t in report["trace"]])
