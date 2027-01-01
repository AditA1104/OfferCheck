"""Private, offline JSON-lines adapter for the dashboard DOM tests only."""
import asyncio
import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

blocked = []


def guard(event, args):
    if event == "socket.__new__" and args[1] == socket.AF_UNIX:
        return
    if event.startswith("socket.") or event in ("subprocess.Popen", "os.system"):
        blocked.append(event)
        raise RuntimeError("Offline only")


if __name__ != "__main__":
    raise ImportError("Run through the acceptance harness")
sys.addaudithook(guard)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tests.test_dashboard import request
from offercheck.api import create_app
from offercheck.providers import PUBLIC_HOSTS, ROUTES
from offercheck.usage import Ledger, Limits

# All publications and organizations below are fictional.
pages = {
    "page": ("fern.edu", "Fern College", "Plant Maps",
             "Fern College offers the Plant Maps course. Plant Maps course materials are free."),
    "course": ("lake.edu", "Lake University", "DS42x",
               "Lake University offers the DS42x course. DS42x course materials are free. "
               "DS42x offers an optional paid verified certificate. Enroll in DS42x here."),
    "intern": ("grove.org", "Grove Labs", "Orbit Scholars",
               "Grove Labs offers the Orbit Scholars internship for 8 weeks. "
               "Apply for Orbit Scholars here. Orbit Scholars is open to undergraduate students."),
}
PUBLIC_HOSTS.update({host: owner for host, owner, _, _ in pages.values()})
PUBLIC_HOSTS["willow.org"]="Willow Labs"
suggestions = [dict(kind=k, quote=v) for k, v in (
    ("title","Open Source Opportunities Bulletin"), ("company","Community Dispatch"),
    ("reference","AX-420"), ("reference","DS42x"), ("company","Cloud Platform"), ("title","undergraduate students"),
    ("employment","internship"), ("reference","2027-09-01"), ("reference","450"),
    ("company","Pine Recruiting"), ("location","Grove Labs"))]


class OfflineClient:
    def initialize(self):
        pass

    def tool(self, name, code):
        self.before_send(name)
        if name == "search":
            return [[p+":"+route, auth] for p, (_, route, auth) in ROUTES.items()], 1
        assert name == "execute"
        # Parse the fixed request object only. Never evaluate code.
        target = json.loads(code.split("produck.call(")[1].split(");")[0])
        p = target["route_id"].split(":")[0]
        calls.append(p)
        if any(marker in code for marker in ("private.invalid", "Pine Recruiting", "4999", "private-marker")):
            blocked.append("private data")
        if scenario == "timeout" and p == "exa":
            raise TimeoutError()
        body = {"gleif":{"data":[]}, "companyenrich":{"companies":[]}}.get(p, {"results":[]})
        if scenario=="bulletin" and p in ("exa","tavily"):
            if "Willow Summer of Code" not in target["body"]["query"]:
                blocked.append("missing program name")
            if p=="exa":
                row=dict(url="https://willowcode.org/guide",title="Willow Summer of Code",
                         text="Willow Summer of Code contributor applications are available here.")
            else:
                row=dict(url="https://willow.org/projects",title="Willow Labs · Willow Summer of Code",
                         content="Willow Labs runs Willow Summer of Code, an open-source mentorship initiative. "
                                 "Apply for Willow Summer of Code at https://willowcode.org/guide")
            body={"results":[row]}
        if scenario in pages:
            host, owner, title, content = pages[scenario]
            url = "https://"+host+"/catalog"
            if p in ("exa","tavily"):
                row = dict(url=url, title=owner+" "+title)
                row["text" if p=="exa" else "content"] = "Plant Maps course catalog" if scenario=="page" else content
                body = {"results":[row]}
            elif p == "firecrawl":
                assert target["body"]["url"] == url
                body = dict(success=True, data=dict(markdown=("Catalog entry. "*350)+content, metadata=dict(statusCode=200,sourceURL=url,title=title)))
        return {"status":200, "body":body}, 1


async def main():
    global scenario, calls
    limits = Limits(application=250, session=250, per_minute=30)
    app = create_app(live=True, contextual=True, ledger=Ledger(limits, ":memory:"))
    with patch("offercheck.providers.Client", OfflineClient), patch("offercheck.context.model_rows", return_value=suggestions):
        for line in sys.stdin:
            packet = json.loads(line)
            path, scenario, calls = packet["path"], packet["scenario"], []
            assert path in ("/health","/extract","/preview","/investigate")
            status, _, data = await request(path, packet.get("body"), app=app)
            assert not blocked
            print(json.dumps(dict(status=status, data=data, calls=calls)), flush=True)


asyncio.run(main())
