"""Real workflow, permission ledger, route checks and MCP JSON over a socket-free stand-in."""
import json
import socket
import ssl
import unittest
from unittest.mock import patch

from offercheck.api import create_app
from offercheck.providers import ROUTES
from offercheck.usage import Ledger, Limits
from test_dashboard import request
from test_usage import payload


class Wire:
    fault = None
    closed = 0

    def __init__(self, host, timeout, context):
        assert host == "agentic.tryproduck.com" and timeout == 15
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED

    def connect(self):
        if self.fault in ("dns", "tls"):
            raise (socket.gaierror if self.fault=="dns" else ssl.SSLError)("internal-marker")

    def request(self, method, path, body, headers):
        assert method=="POST" and path=="/mcp"
        packet = json.loads(body)
        self.stage = packet["params"].get("name", packet["method"])
        self.identifier = packet.get("id")
        if self.stage == self.fault:
            raise TimeoutError("internal-marker")

    def getresponse(self):
        self.status = 202 if not self.identifier else 200
        if self.fault=="authentication":
            self.status=401
        if self.fault=="session" and self.stage=="search":
            self.status=410
        return self

    def getheader(self, name, default=None):
        return {"Content-Type":"application/json","Mcp-Session-Id":"offline-session"}.get(name,default)

    def read(self, limit):
        if self.stage=="initialize":
            result={"protocolVersion":"2025-06-18"}
        else:
            value = ([[p+":"+route,access] for p,(_,route,access) in ROUTES.items()]
                     if self.stage=="search" else {"status":200,"body":{"companies":[],"data":[],"results":[]}})
            result={"content":[{"type":"text","text":json.dumps({"result":value})}]}
        return json.dumps({"id":self.identifier,"jsonrpc":"2.0","result":result}).encode()

    def close(self):
        Wire.closed += 1


class Gateway(unittest.IsolatedAsyncioTestCase):
    async def test_phases_recovery_and_dispatch(self):
        ledger=Ledger(Limits(investigation=1,per_minute=20),":memory:")
        self.addCleanup(ledger.db.close)
        app=create_app(live=True,ledger=ledger)
        with patch("offercheck.mcp.os") as env, patch("offercheck.mcp.http.client.HTTPSConnection",Wire), \
                patch("ssl.SSLContext.load_default_certs"):
            for n,(fault,phase,searches,attempts) in enumerate([
                ("configuration","configuration",0,0),("dns","dns",0,0),("tls","tls",0,0),
                ("authentication","authentication",0,0),("initialize","initialization",0,0),
                ("notifications/initialized","initialization",0,0),("session","session",1,0),
                ("search","discovery",1,0),("execute","execution",1,1),(None,"completed",1,1)]):
                with self.subTest(phase=phase):
                    Wire.fault=fault
                    env.environ={} if fault=="configuration" else {"PRODUCK_API_KEY":"offline-fixture"}
                    status,_,stream=await request("/investigate",payload("Briar "+chr(65+n),n),app=app)
                    self.assertEqual(status,200)
                    self.assertNotIn("internal-marker",stream)
                    self.assertNotIn("offline-session",stream)
                    result=json.loads(stream.strip().splitlines()[-1][6:])
                    self.assertIn(phase,result["diagnostics"]["companyenrich"])
                    self.assertEqual(result["usage"]["discoveries"],searches)
                    self.assertEqual(result["usage"]["attempts"],attempts)
                    self.assertEqual(result["usage"]["confirmed"],int(not fault))
                    self.assertEqual(result["local_only"],bool(fault))
            self.assertEqual(ledger.remaining(),13)
            self.assertGreater(Wire.closed,10)
