"""Only fixed templates and reviewed public fields can reach Produck."""
import hashlib
import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .assessment import EMPLOYERS, normalize, public_term
from .opportunity import EXA, TAVILY, PARTNER
from .mcp import Client, require, GatewayFailure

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
    if (url.hostname.endswith((".local",".internal",".localhost",".lan",".home",".arpa",".onion",".invalid"))
            or any(x.startswith(("xn--","-")) or x.endswith("-") or len(x)>63 for x in url.hostname.split("."))
            or re.search(r"(?i)(?:^|/)(?:token|reset|invite|password|private|signin|login|download|oauth|auth)(?:/|$)",url.path)
            or re.search(r"[A-Za-z0-9_]{32,}",url.path)):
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


# Reviewed public publishing hosts. Never infer ownership from a search result.
PUBLIC_HOSTS = {host: e.brand for e in EMPLOYERS for host in (e.domain,"www."+e.domain,*e.careers)}
PUBLIC_HOSTS.update({"cs50.harvard.edu":"Harvard University","www.harvard.edu":"Harvard University",
                     "www.edx.org":"edX","edx.org":"edX","learn.microsoft.com":"Microsoft",
                     "news.microsoft.com":"Microsoft","careers.google.com":"Google"})
PARTNER_DOMAINS = {"IBM":"ibm.com","Deloitte":"deloitte.com","Infosys":"infosys.com",
                   "Oracle":"oracle.com","Cognizant":"cognizant.com"}
for brand, root in PARTNER_DOMAINS.items():
    PUBLIC_HOSTS.update({root:brand,"www."+root:brand})
# Exact program publications, never a wildcard for withgoogle.com or developer content.
PUBLIC_PAGES = frozenset({
    ("Google","Google","https://summerofcode.withgoogle.com/"),
    ("Google","Google","https://summerofcode.withgoogle.com"),
    ("Google","Google","https://developers.google.com/open-source/gsoc/faq"),
})


@dataclass(frozen=True)
class PublicPage:
    url: str
    owner: str


def approved_page(page, employer):
    if not isinstance(page,PublicPage) or not isinstance(page.url,str) or not page.owner:
        return False
    url = link(page.url)
    if not url or not (PUBLIC_HOSTS.get(url.hostname)==page.owner or
                       (PUBLIC_HOSTS.get(url.hostname,"").endswith(" University") and
                        normalize(PUBLIC_HOSTS[url.hostname]).removesuffix(" university")==normalize(page.owner)) or
                       (employer.brand,page.owner,page.url) in PUBLIC_PAGES):
        return False
    return bool(len(url.path)<=280 and not re.search(
        r"(?i)login|sign-?in|auth|forms?|private|admin|account|redirect|apply(?:/|$)|portal|token|password|download|"
        r"checkout|register|signup|session|callback|/go/|/out/|//|\.(?!html?$|aspx$|php$)\w+$",url.path))


def normalize_body(provider, raw):
    """Decode bounded, known provider envelopes. Never search arbitrary nested values."""
    key = {"companyenrich":"companies","gleif":"data","exa":"results","tavily":"results","firecrawl":"data"}[provider]
    for _ in range(6):
        if isinstance(raw,str):
            raw=json.loads(raw)
            continue
        if isinstance(raw,list):
            require(provider!="firecrawl")
            raw={key:raw}
        require(isinstance(raw,dict))
        if type(raw.get("status")) is int and not 200 <= raw["status"] < 300:
            raise GatewayFailure("provider_http_error")
        if raw.get("error") or raw.get("errors") or raw.get("success") is False:
            raise GatewayFailure("provider_error")
        if provider=="firecrawl" and isinstance(raw.get("data"),dict) and "markdown" in raw["data"]:
            require(raw.get("success") is True and isinstance(raw["data"].get("metadata"),dict)
                    and isinstance(raw["data"]["markdown"],str) and raw["data"]["markdown"].strip())
            return raw
        rows=raw.get(key)
        if provider=="companyenrich" and rows is None:
            rows=raw.get("items",raw.get("results"))
        if isinstance(rows,list) and provider!="firecrawl":
            valid=[]
            for row in rows[:25]:
                if not isinstance(row,dict):
                    continue
                if provider=="companyenrich":
                    domain=row.get("domain")
                    if not isinstance(domain,str) or not isinstance(row.get("name"),str):
                        continue
                    row=dict(row,domain=domain.lower().removeprefix("www."))
                elif provider=="gleif":
                    require(isinstance(row.get("attributes"),dict) and isinstance(row.get("id"),str))
                else:
                    if not isinstance(row.get("url"),str):
                        continue
                    row=dict(row,title=row.get("title") or "")
                valid.append(row)
            require(not rows or valid)
            if provider in ("gleif","companyenrich"):
                require(len(valid)==len(rows[:25]))
            return {key:valid}
        raw=next((raw[k] for k in ("data","result","body","response") if k in raw),None)
    raise GatewayFailure("response_validation")


def request_for(provider, employer, role, target=None, fallback=False):
    require(role is None or public_term(role))
    research = isinstance(target, tuple) and provider in ("exa", "tavily") and not fallback
    if provider=="exa" and target=="identity":
        require(not fallback and role and public_term(employer.brand) and not employer.domain)
        return {"body":dict(query=f'"{employer.brand}" "{role}" official careers hiring',
                            type="fast",numResults=5,contents={"text":{"maxCharacters":1200}})}
    if not employer.brand:
        require(research and not employer.legal and not employer.domain and not employer.careers
                and len(target)>=3 and public_term(target[1]))
    elif employer not in EMPLOYERS:
        require(public_term(employer.brand) and employer.brand == employer.legal)
        if employer.domain:
            require(candidate_domain(employer.domain) and employer.careers == (
                employer.domain, "careers." + employer.domain, "jobs." + employer.domain))
        else:
            require(not employer.careers and (research or (provider=="firecrawl" and approved_page(target,employer)) or provider in ("companyenrich", "gleif", "tavily"))
                    and not fallback)
    if research:
        scope=None
        region=""
        if len(target)==6:
            require(provider=="exa" and public_term(target[5]) and not any(target[3:5]))
            region=target[5]
            target=target[:3]
        if len(target)==4:
            require(provider=="exa" and (candidate_domain(target[3]) or target[3] in PUBLIC_HOSTS))
            scope=target[3]
            target=target[:3]
        require(len(target) in (3,5) and all(isinstance(t, str) for t in target))
        partner = None
        partner_name = ""
        if len(target)==5:
            partner = next((e for e in EMPLOYERS if (e.brand,e.domain)==target[3:]),None)
            require(provider=="tavily" and target[0]==PARTNER and partner != employer)
            require(partner or (target[4] and PARTNER_DOMAINS.get(target[3])==target[4]) or (not target[4] and public_term(target[3])))
            partner_name, partner_domain = target[3:]
            target = target[:3]
        objective, name, year = target
        require(objective in (EXA if provider=="exa" else TAVILY))
        require(not role and (name == "" or public_term(name)))
        require(year == "" or (provider == "tavily" and re.fullmatch(r"(?:19|20)[0-9]{2}", year)))
        query = " ".join(filter(None, [f'"{employer.brand}"' if employer.brand else "", f'"{name}"' if name else "", region, year, objective]))
        if provider == "exa":
            return {"body": dict(query=query, **({"includeDomains":[scope]} if scope else {}), numResults=5, type="fast", contents={"text":{"maxCharacters":2400}})}
        if partner_name and partner_domain:
            return {"body": dict(query=query+" "+partner_name, include_domains=[partner_domain],
                                 max_results=6, search_depth="basic")}
        if partner_name:
            query += ' "' + partner_name + '"'
        return {"body": dict(query=query, max_results=6, search_depth="basic")}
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
            require(target in (None, "archive") or
                    isinstance(target, str) and re.fullmatch(r"(?:19|20)[0-9]{2}", target))
            prefix = "archived " if target else ""
            if target and target != "archive":
                prefix += target + " "
            query = (f'"{employer.brand}" {prefix}recruitment fraud advisory hiring fees'
                     if employer.domain or target else
                     f'"{employer.brand}" recruitment fraud advisory company registration')
            search = {"query": query}
        return {"body": dict(search, max_results=3 if fallback else 6, search_depth="basic")}
    if provider=="firecrawl" and approved_page(target,employer):
        require(not role and not fallback)
        return {"body":{"url":target.url,"onlyMainContent":True,"formats":["markdown"]}}
    require(provider == "firecrawl" and official(target, employer))
    url = link(target)
    require(employer in EMPLOYERS and url.hostname in PATHS and
            re.fullmatch(PATHS[url.hostname], url.path))
    return {"body": {"url": target, "onlyMainContent": True, "formats": ["markdown"]}}


class Local:
    mode = "local"


class Live:
    mode = "live"

    def __init__(self, permit=None):
        self.permit = permit

    def discover(self, provider):
        require(self.permit is not None)
        query, path, access = ROUTES[provider]
        client = Client()
        self.permit.check()
        client.progress = lambda phase: self.permit.progress(provider, phase)
        client.before_send = lambda stage: self.permit.dispatch(provider, stage)
        client.initialize()
        code = """async () => {
          const found = await produck.search(%s, {provider: %s});
          return found.candidates.map(c => [c.routeId, c.auth_status]);
        }""" % (json.dumps(query), json.dumps(provider))
        rows, _ = client.tool("search", code)
        require(isinstance(rows, list) and [provider + ":" + path, access] in rows)
        return client

    def execute(self, client, provider, employer, role, target, fallback):
        require(self.permit is not None)
        inputs = request_for(provider, employer, role, target, fallback)
        request = dict(inputs, route_id=provider + ":" + ROUTES[provider][1])
        code = """async () => {
          const r = await produck.call(%s);
          return {status:r.status, body:r.body, truncated:r.body_truncated};
        }""" % json.dumps(request)
        self.permit.check()
        digest = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
        client.before_send = lambda stage: self.permit.dispatch(provider, stage, digest)
        result, _ = client.tool("execute", code)
        if isinstance(result,str):
            try:
                result=json.loads(result)
            except ValueError:
                raise GatewayFailure("invalid_envelope") from None
        if isinstance(result, dict) and type(result.get("status")) is int and 100 <= result["status"] <= 599:
            self.permit.complete(provider)
        require(isinstance(result,dict) and type(result.get("status")) is int)
        if result["status"] != 200:
            raise GatewayFailure("provider_http_error")
        if result.get("truncated"):
            raise GatewayFailure("truncated_response")
        return result["body"]


def title_matches(title, role, employer):
    if not isinstance(title, str) or len(title) > 240:
        return False
    parts = re.split(r" (?:at|[-–—|]) ", normalize(title))
    return parts[0] == normalize(role) and all(
        part in {normalize(employer.brand), normalize(employer.legal), "careers",
                 normalize(employer.brand) + " careers"} for part in parts[1:])


def candidates(body, employer, role):
    for row in body["results"][:5]:
        if not isinstance(row, dict):
            continue
        url = row.get("url")
        if official(url, employer) and title_matches(row.get("title"), role, employer):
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
