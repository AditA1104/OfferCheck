"""Explicit live smoke test with fixed public inputs. No user-supplied code."""
import json
from pathlib import Path
import socket
import ssl
import sys
from time import monotonic
from urllib.parse import urlsplit

from .mcp import Client, Failure, require

ROUTES = {
    "gleif": ("search lei records", "gleif:get:/lei-records", "public", {
        "query": {"filter[entity.legalName]": "Microsoft Corporation",
                  "filter[entity.jurisdiction]": "US-WA", "page[size]": 3}}),
    "exa": ("web search", "exa:post:/search", "instant", {
        "body": {"query": "Microsoft Software Engineer job opening",
                 "includeDomains": ["apply.careers.microsoft.com", "careers.microsoft.com"],
                 "numResults": 3, "type": "fast"}}),
}


def discover(client, provider):
    query, route, access, _ = ROUTES[provider]
    code = """async () => {
      const found = await produck.search(%s, {provider: %s});
      return found.candidates.map(c => [c.routeId, c.auth_status]);
    }""" % (json.dumps(query), json.dumps(provider))
    candidates, elapsed = client.tool("search", code)
    require(isinstance(candidates, list) and [route, access] in candidates,
            "approved route or access mode unavailable")
    print(provider, "discovered", route, elapsed, "ms")


def summarize(provider, body):
    if provider == "gleif":
        for row in body["data"]:
            attrs = row["attributes"]
            entity = attrs["entity"]
            if entity["legalName"]["name"].upper() == "MICROSOFT CORPORATION":
                require(entity["status"] == "ACTIVE" and
                        attrs["registration"]["status"] == "ISSUED",
                        "unexpected entity status")
                return "Microsoft Corporation ACTIVE / ISSUED"
        raise Failure("no exact legal name match")
    count = 0
    for row in body["results"]:
        url = urlsplit(row["url"])
        if (url.scheme == "https" and url.netloc in
                ROUTES["exa"][3]["body"]["includeDomains"] and
                "software engineer" in row["title"].lower()):
            count += 1
    require(count, "no matching Microsoft careers results")
    return f"{count} matching careers search results"


def execute(client, provider):
    _, route, _, inputs = ROUTES[provider]
    request = json.dumps({"route_id": route, **inputs})
    code = """async () => {
      const r = await produck.call(%s);
      return {status:r.status, body:r.body, latency:r.latency_ms};
    }""" % request
    # Persist only the attempt, even if the response is lost.
    marker = Path(__file__).resolve().parents[2] / (".attempt-" + provider)
    try:
        marker.touch(exist_ok=False)
    except FileExistsError:
        raise Failure("execution already reserved") from None
    result, elapsed = client.tool("execute", code)
    require(result["status"] == 200, "provider did not return HTTP 200")
    latency = result.get("latency")
    require(type(latency) is int and 0 <= latency <= 120000)
    print(provider, "HTTP 200", latency, "ms provider,", elapsed, "ms MCP")
    print(summarize(provider, result["body"]))


def attempt(label, operation):
    start = monotonic()
    try:
        operation()
        return True
    except Failure as error:
        reason = str(error)
    except socket.gaierror:
        reason = "DNS resolution failed"
    except ssl.SSLError:
        reason = "TLS failed"
    except TimeoutError:
        reason = "timeout"
    except OSError:
        reason = "network or local I/O failure"
    except Exception:
        reason = "configuration or response validation failed"
    print(label, reason, round((monotonic() - start) * 1000), "ms")
    return False


def main():
    require(sys.argv[1:] == ["--live-free-credits"], "explicit live mode required")
    client = Client()
    if not attempt("initialize", client.initialize):
        return 1
    success = True
    for provider in ROUTES:
        if attempt(provider + " discovery", lambda: discover(client, provider)):
            success &= attempt(provider + " execution", lambda: execute(client, provider))
        else:
            success = False
    return int(not success)


if __name__ == "__main__":
    if sys.argv[1:] != ["--live-free-credits"]:
        sys.exit("Live mode requires --live-free-credits")
    sys.exit(main())
