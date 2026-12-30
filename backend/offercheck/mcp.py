"""Small synchronous Streamable HTTP client for sequential MCP calls."""
import http.client
import json
import os
import secrets
import ssl
from time import monotonic

HOST = "agentic.tryproduck.com"
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
LIMIT = 1_000_000


class Failure(Exception):
    """Only static, locally authored messages may be displayed."""


def require(condition, reason="invalid response"):
    if not condition:
        raise Failure(reason)


def reply(response, request_id):
    mime = response.getheader("Content-Type", "").split(";")[0].strip().lower()
    if mime == "application/json":
        data = response.read(LIMIT + 1)
        require(len(data) <= LIMIT, "oversized reply")
        message = json.loads(data)
    else:
        require(mime == "text/event-stream", "unsupported content type")
        remaining = LIMIT
        lines = []
        while True:
            line = response.readline(remaining + 1)
            remaining -= len(line)
            require(line and remaining >= 0, "incomplete or oversized stream")
            if line.startswith(b"data:"):
                lines.append(line[5:].strip())
            if line.strip() or not lines:
                continue
            message = json.loads(b"\n".join(lines))
            lines.clear()
            if isinstance(message, dict) and "id" not in message and "method" in message:
                continue  # Ignore notifications, never act on server instructions.
            break
    require(isinstance(message, dict) and message.get("jsonrpc") == "2.0")
    require(message.get("id") == request_id)
    require("error" not in message and isinstance(message.get("result"), dict),
            "MCP request rejected")
    return message["result"]


class Client:
    def __init__(self):
        self.session = None
        self.version = None

    def post(self, method, params, notify=False):
        packet = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            packet["id"] = secrets.token_hex(12)
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        if self.session:
            headers["Mcp-Session-Id"] = self.session

        # Direct HTTPS, no redirects, environment proxies or automatic retries.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs()
        conn = http.client.HTTPSConnection(HOST, timeout=15, context=context)
        try:
            conn.connect()
            conn.auto_open = False
            headers["Authorization"] = "Bearer " + os.environ["PRODUCK_API_KEY"]
            conn.request("POST", "/mcp", json.dumps(packet), headers)
            response = conn.getresponse()
            if response.status != (202 if notify else 200):
                raise Failure(f"HTTP {response.status}")
            if method == "initialize":
                session = response.getheader("Mcp-Session-Id")
                if session is not None:
                    require(0 < len(session) <= 512 and
                            all(33 <= ord(c) <= 126 for c in session))
                    self.session = session
            if not notify:
                return reply(response, packet["id"])
        finally:
            conn.close()

    def initialize(self):
        result = self.post("initialize", {
            "protocolVersion": VERSIONS[0], "capabilities": {},
            "clientInfo": {"name": "offercheck", "version": "0.1.0"},
        })
        require(result.get("protocolVersion") in VERSIONS, "unsupported MCP version")
        self.version = result["protocolVersion"]
        self.post("notifications/initialized", {}, notify=True)

    def tool(self, name, code):
        require(name in ("search", "execute") and self.version)
        start = monotonic()
        result = self.post("tools/call", {"name": name, "arguments": {"code": code}})
        require(not result.get("isError"), "tool failed")
        block, = result["content"]
        require(block["type"] == "text")
        envelope = json.loads(block["text"])
        require(not envelope.get("error") and envelope.get("result") is not None,
                "Produck returned no usable result")
        return envelope["result"], round((monotonic() - start) * 1000)
