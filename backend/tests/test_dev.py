"""Test development settings and reload detection without opening a socket."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import uvicorn
from uvicorn.supervisors.statreload import StatReload

import dev
from test_dashboard import request, SAMPLE


class DevelopmentTests(unittest.IsolatedAsyncioTestCase):
    @patch("dev.uvicorn.run")
    def test_reject_live_flag(self, run):
        with patch.object(sys, "argv", ["dev.py", "--live-free-credits"]):
            with self.assertRaises(SystemExit):
                dev.main()
        run.assert_not_called()

    async def test_demo_and_reload(self):
        with patch.object(sys, "argv", ["dev.py"]), patch.object(sys, "path", sys.path.copy()), \
                patch("builtins.print"), patch("dev.uvicorn.run") as run:
            dev.main()
        args, settings = run.call_args
        self.assertEqual((settings["host"], settings["port"]), ("127.0.0.1", 8000))
        self.assertTrue(settings["reload"])
        self.assertFalse(settings["access_log"])
        self.assertFalse(settings["proxy_headers"])
        config = uvicorn.Config(*args, **settings, reload_delay=0, log_config=None, loop="asyncio")
        self.assertEqual(config.reload_dirs, [dev.BACKEND])
        config.load()
        app = config.loaded_app
        status, _, health = await request("/health", app=app)
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(health)["live_available"])
        self.assertEqual((await request("/investigate", dict(SAMPLE, mode="live"), app=app))[0], 403)
        self.assertEqual((await request("/investigate", SAMPLE, app=app))[0], 403)
        _, _, body = await request("/investigate", dict(SAMPLE, mode="local"), app=app)
        self.assertEqual(json.loads(body.strip().splitlines()[-1][6:])["mode"], "local")

        with tempfile.TemporaryDirectory(dir=dev.BACKEND) as tmp:
            config.reload_dirs = [Path(tmp)]
            probe = Path(tmp) / "change.py"
            probe.write_text("# synthetic change\n")
            watcher = StatReload(config, target=lambda sockets: None, sockets=[])
            self.assertIsNone(watcher.should_restart())
            later = probe.stat().st_mtime + 2
            os.utime(probe, (later, later))
            self.assertEqual(watcher.should_restart(), [probe.resolve()])
