"""Run with python -I -B offline.py from backend. No real MCP access."""
import socket
import sys
import unittest
from pathlib import Path

blocked = []


def deny(event, args):
    if event == "socket.__new__" and args[1] == socket.AF_UNIX:
        return  # asyncio uses a local socketpair to wake the event loop.
    if event.startswith("socket.") or event in ("subprocess.Popen", "os.system"):
        blocked.append(event)
        raise RuntimeError("Offline test guard")


sys.addaudithook(deny)
sys.path.insert(0, str(Path(__file__).resolve().parent))
suite = unittest.defaultTestLoader.discover("tests")
result = unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(int(not result.wasSuccessful() or bool(blocked)))
