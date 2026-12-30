"""Offline only. Synthetic fixtures never contact a provider."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from offercheck import probe
from offercheck.mcp import Client, Failure, reply


def response(data, mime="application/json"):
    stream = io.BytesIO(data)
    stream.getheader = lambda *args: mime
    return stream


class OfflineTests(unittest.TestCase):
    def test_json_and_stream(self):
        raw = b'{"jsonrpc":"2.0","id":"abc","result":{"ok":true}}'
        self.assertTrue(reply(response(raw), "abc")["ok"])
        stream = b'data: {"method":"notice"}\n\ndata: ' + raw + b'\n\n'
        self.assertTrue(reply(response(stream, "text/event-stream"), "abc")["ok"])

    def test_wrong_id_and_oversize(self):
        for data in (b'{"jsonrpc":"2.0","id":"other"}', b"x" * 1000001):
            with self.assertRaises(Failure):
                reply(response(data), "abc")

    def test_redirect_rejected(self):
        with patch("offercheck.mcp.os") as env, patch(
                "offercheck.mcp.http.client.HTTPSConnection") as connection:
            env.environ = {"PRODUCK_API_KEY": "synthetic"}
            conn = connection.return_value
            conn.getresponse.return_value.status = 302
            with self.assertRaises(Failure):
                Client().initialize()
            self.assertEqual(connection.call_args.args, ("agentic.tryproduck.com",))
            self.assertEqual(conn.request.call_args.args[:2], ("POST", "/mcp"))
            conn.request.assert_called_once()
            conn.close.assert_called_once()

    def test_block_unknown_routes_and_managed_access(self):
        client = Mock()
        for row in (["other", "instant"], ["exa:post:/search", "connect_required"]):
            client.tool.return_value = ([row], 1)
            with self.assertRaises(Failure):
                probe.discover(client, "exa")

    def test_untrusted_error_is_hidden(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertFalse(probe.attempt("test", Mock(side_effect=ValueError("private"))))
        self.assertNotIn("private", output.getvalue())

    def test_unrelated_domain(self):
        with self.assertRaises(Failure):
            probe.summarize("exa", {"results": [{
                "url": "https://careers.microsoft.com.example.org/",
                "title": "Software Engineer"}]})

    @patch("offercheck.probe.Path.touch", side_effect=[None, FileExistsError()])
    def test_timeout_consumes_attempt(self, touch):
        client = Mock()
        client.tool.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            probe.execute(client, "gleif")
        with self.assertRaises(Failure):
            probe.execute(client, "gleif")
        client.tool.assert_called_once()

    @patch("offercheck.probe.Path.touch")
    @patch("offercheck.probe.Client")
    def test_offline_pipeline(self, client, touch):
        entity = {"legalName": {"name": "Microsoft Corporation"}, "status": "ACTIVE"}
        records = {"data": [{"attributes": {
            "entity": entity, "registration": {"status": "ISSUED"}}}]}
        jobs = {"results": [{"url": "https://careers.microsoft.com/",
                             "title": "Software Engineer"}]}
        tool = client.return_value.tool
        tool.side_effect = [
            ([["gleif:get:/lei-records", "public"]], 1),
            ({"status": 200, "body": records, "latency": 1}, 2),
            ([["exa:post:/search", "instant"]], 1),
            ({"status": 200, "body": jobs, "latency": 1}, 2)]
        with patch("sys.argv", ["probe", "--live-free-credits"]), redirect_stdout(io.StringIO()):
            self.assertEqual(probe.main(), 0)
        self.assertEqual([call.args[0] for call in tool.call_args_list],
                         ["search", "execute", "search", "execute"])
