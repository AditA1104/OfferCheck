"""Credential-free smoke check for the disabled research pilot only."""
from http.client import HTTPSConnection
import json
import sys

HOST = "offercheck-research-pilot.onrender.com"


def fetch(path, mime, data=None):
    # Direct verified HTTPS. No cookies, redirects, proxy settings or retries.
    connection = HTTPSConnection(HOST, timeout=75)
    try:
        if data is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(data), {
                "Origin": "https://" + HOST, "Content-Type": "application/json",
                "X-OfferCheck": "1"})
        response = connection.getresponse()
        if response.status != 200 or response.headers.get_content_type() != mime:
            raise ValueError
        if path == "/":
            csp = response.getheader("Content-Security-Policy", "").split("; ")
            if not {"default-src 'none'", "script-src 'self'", "connect-src 'self'",
                    "frame-ancestors 'none'"}.issubset(csp):
                raise ValueError
        body = response.read(524289)
        if not 0 < len(body) <= 524288:
            raise ValueError
        return body.decode()
    finally:
        connection.close()


def check():
    state = json.loads(fetch("/health", "application/json"))
    if (state["ready"] is not True or state["hosted"] is not True
            or state["pilot"] is not False or state["live_available"] is not False
            or state["availability"] != "database_checked"):
        raise ValueError
    page = fetch("/", "text/html")
    if not all(token in page for token in ('data-hosted="true"', 'href="/dashboard.css"',
                                          'src="/dashboard.js"')):
        raise ValueError
    fetch("/dashboard.css", "text/css")
    fetch("/dashboard.js", "text/javascript")
    print("PASS disabled pilot, hosted page, CSP and asset types")
    offer = {"message": "Employer: Juniper Studio\nPosition: Lab Assistant\n"
                        "Please pay a registration fee before joining."}
    fields = json.loads(fetch("/extract", "application/json", offer))["fields"]
    if fields["company"] != "Juniper Studio" or fields["title"] != "Lab Assistant":
        raise ValueError
    offer.update(company="Juniper Studio", title="Lab Assistant", mode="local")
    stream = fetch("/investigate", "text/event-stream", offer)
    result = json.loads(stream.strip().splitlines()[-1].removeprefix("data: "))
    if (result["stage"] != "report" or result["local_only"] is not True
            or result["hosted"] is not True or result["heuristic_points"] < 40):
        raise ValueError
    print("PASS synthetic extraction and rules-only streamed assessment")


if __name__ == "__main__":
    try:
        check()
    except Exception:
        sys.exit("STOP pilot unavailable or unexpected response. Research must stay disabled.")
