"""Only fixed templates and reviewed public fields can reach Produck."""
import json
import re
from urllib.parse import urlsplit

from .assessment import EMPLOYERS, normalize, public_term
from .mcp import Client, require

ROUTES = {
    "companyenrich": ("company lookup by domain", "get:/v2/companies/autocomplete", "instant"),
    "gleif": ("search lei records", "get:/lei-records", "public"),
    "exa": ("web search", "post:/search", "instant"),
    "tavily": ("web search", "post:/search", "instant"),
    "firecrawl": ("scrape url", "post:/scrape", "instant"),
}


def link(value):
    if not isinstance(value, str) or len(value) > 512 or not re.fullmatch(
            r"https://[a-zA-Z0-9.-]+(?:/[a-zA-Z0-9._~/-]*)?", value):
        return None
    url = urlsplit(value)
    if not re.fullmatch(r"(?:[a-zA-Z0-9-]+\.)+[A-Za-z]{2,}", url.netloc):
        return None
    if any(p in (".", "..") for p in url.path.split("/")):
        return None
    return url


def candidate_domain(value):
    # Discovery can suggest a search scope, never a new automatic scrape destination.
    return (isinstance(value, str) and bool(re.fullmatch(
        r"[a-z][a-z0-9-]{0,60}[a-z0-9]\.(?:com|org|net|io|ai|dev|tech|co|in|de|fr|ca|us|co\.uk|co\.in)",
        value)) and not value.startswith("xn--") and value not in {
            "gmail.com", "outlook.com", "yahoo.com", "example.com", "example.org", "example.net"})


def official(value, employer):
    url = link(value)
    if not url or url.netloc not in employer.careers:
        return False
    return bool(re.search(r"/(?:jobs?|details|job-details|jobdetail|careers)/", url.path.lower()))


# Curated hosts and non-redirecting job path shapes only. Never user links.
PATHS = {
    "apply.careers.microsoft.com": r"/careers/job/[0-9]{5,24}",
    "jobs.apple.com": r"/[a-z]{2}-[a-z]{2}/details/[0-9]{5,24}/[a-zA-Z0-9-]{1,160}",
    "www.amazon.jobs": r"/[a-z]{2}/jobs/[0-9]{5,24}/[a-zA-Z0-9-]{1,160}",
    "www.google.com": r"/about/careers/applications/jobs/results/[0-9]{5,24}-[a-zA-Z0-9-]{1,160}/?",
    "careers.adobe.com": r"/[a-z]{2}/[a-z]{2}/job/[A-Za-z0-9-]{4,40}/[A-Za-z0-9-]{1,160}",
}


def request_for(provider, employer, role, target=None, fallback=False):
    require(role is None or public_term(role))
    if employer not in EMPLOYERS:
        require(public_term(employer.brand) and employer.brand == employer.legal)
        if employer.domain:
            require(candidate_domain(employer.domain) and employer.careers == (
                employer.domain, "careers." + employer.domain, "jobs." + employer.domain))
        else:
            require(not employer.careers and provider in ("companyenrich", "gleif", "tavily")
                    and not fallback)
    if provider == "gleif":
        return {"query": {"filter[entity.legalName]": employer.legal, "page[size]": 5}}
    if provider == "companyenrich":
        return {"query": {"query": employer.brand}}
    if provider == "exa":
        require(role)
        return {"body": {"query": f"{employer.brand} {role} job opening",
                         "includeDomains": list(employer.careers), "numResults": 3, "type": "fast"}}
    if provider == "tavily":
        if fallback:
            require(role)
            search = {"query": f"{employer.brand} {role} jobs",
                      "include_domains": list(employer.careers)}
        else:
            query = (f"{employer.brand} recruitment fraud warning" if employer.domain else
                     f'"{employer.brand}" company registration independent business profile')
            search = {"query": query,
                      **({"exclude_domains": [employer.domain]} if employer.domain else {})}
        return {"body": dict(search, max_results=3, search_depth="basic")}
    require(provider == "firecrawl" and official(target, employer))
    url = link(target)
    require(employer in EMPLOYERS and url.hostname in PATHS and
            re.fullmatch(PATHS[url.hostname], url.path))
    return {"body": {"url": target, "onlyMainContent": True, "formats": ["markdown"]}}


class Live:
    mode = "live"

    def discover(self, provider):
        query, path, access = ROUTES[provider]
        client = Client()
        client.initialize()
        code = """async () => {
          const found = await produck.search(%s, {provider: %s});
          return found.candidates.map(c => [c.routeId, c.auth_status]);
        }""" % (json.dumps(query), json.dumps(provider))
        rows, _ = client.tool("search", code)
        require(isinstance(rows, list) and [provider + ":" + path, access] in rows)
        return client

    def execute(self, client, provider, employer, role, target, fallback):
        inputs = request_for(provider, employer, role, target, fallback)
        request = dict(inputs, route_id=provider + ":" + ROUTES[provider][1])
        code = """async () => {
          const r = await produck.call(%s);
          return {status:r.status, body:r.body, truncated:r.body_truncated};
        }""" % json.dumps(request)
        result, _ = client.tool("execute", code)
        require(result["status"] == 200 and not result.get("truncated"))
        require(isinstance(result["body"], dict))
        return result["body"]


def candidates(body, employer, role):
    for row in body["results"][:5]:
        url = row["url"]
        if official(url, employer) and normalize(role) in normalize(row["title"]):
            yield url


class Demo:
    mode = "synthetic"

    def discover(self, provider):
        return None

    def execute(self, client, provider, employer, role, target, fallback):
        request_for(provider, employer, role, target, fallback)
        if employer.brand != "Microsoft":
            return {"companies": [], "data": [], "results": []}
        entity = {"legalName": {"name": employer.legal}, "status": "ACTIVE"}
        job = {"url": "https://apply.careers.microsoft.com/careers/job/00000000",
               "title": "Software Engineer at Microsoft"}
        return {
            "companyenrich": {"companies": [{"name": employer.brand, "domain": employer.domain}]},
            "gleif": {"data": [{"id": "00000000000000000000", "attributes": {
                "entity": entity, "registration": {"status": "ISSUED"}}}]},
            "exa": {"results": [job]},
            "tavily": {"results": [job] if fallback else []},
            "firecrawl": {"success": True, "data": {"markdown": "# Software Engineer",
                          "metadata": {"statusCode": 200, "sourceURL": target}}},
        }[provider]
