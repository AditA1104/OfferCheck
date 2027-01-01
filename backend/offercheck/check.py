"""Fixed public Microsoft smoke test. No recruitment data in arguments."""
import asyncio
import json
import sys
import secrets
import sqlite3

from .assessment import public_fields
from .usage import Denied, Ledger, Limits, storage
from .mcp import configured

from .providers import Demo, Live
from .workflow import Investigation


async def main():
    if sys.argv[1:] not in ([], ["--live-free-credits"]):
        sys.exit("Expected no arguments or --live-free-credits")
    permit = None
    fields = public_fields("Microsoft", "Software Engineer")
    if sys.argv[1:]:
        if not configured() or not sys.stdin.isatty():
            sys.exit("Live CLI requires configured backend and interactive approval.")
        print("Public search terms", json.dumps(fields))
        if input("Confirm up to five executions on free credits only [approve] ") != "approve":
            sys.exit("Cancelled")
        try:
            permit = Ledger(Limits(), storage()).begin(secrets.token_hex(16), fields)
        except (Denied, sqlite3.Error, OSError):
            sys.exit("Live submission blocked by usage controls.")
    try:
        gateway = Live(permit) if permit else Demo()
        agent = Investigation(gateway, lambda event: print(json.dumps(event), flush=True),
                              budget=permit.budget if permit else 5)
        report = await agent.run("Microsoft", "Software Engineer", "micr0soft.example",
                                 "Pay the registration fee before your interview.",
                                 confirmed=fields if permit else None)
    finally:
        if permit:
            usage = permit.finish()
    if permit:
        report["usage"] = usage
    print(json.dumps(report, indent=2))
    return int(any(item["state"] == "unavailable" for item in report["evidence"]))


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
