"""Fixed public Microsoft smoke test. No recruitment data in arguments."""
import asyncio
import json
import sys

from .providers import Demo, Live
from .workflow import Investigation


async def main():
    if sys.argv[1:] not in ([], ["--live-free-credits"]):
        sys.exit("Expected no arguments or --live-free-credits")
    gateway = Live() if sys.argv[1:] else Demo()
    agent = Investigation(gateway, lambda event: print(json.dumps(event), flush=True))
    report = await agent.run("Microsoft", "Software Engineer", "micr0soft.example",
                             "Pay the registration fee before your interview.")
    print(json.dumps(report, indent=2))
    return int(any(item["state"] == "unavailable" for item in report["evidence"]))


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
