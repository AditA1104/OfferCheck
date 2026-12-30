"""One transient investigation. All network work runs off the event loop."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
import re

from .assessment import EMPLOYERS, Employer, public_fields, ROLES, finding, indicators, lookup, normalize, report, sender_check
from .mcp import Failure
from .context import dated_message, occupation
from .providers import candidate_domain, candidates, link, request_for

POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="produck")


class Investigation:
    def __init__(self, gateway, emit, seconds=45, budget=5):
        self.gateway = gateway
        self.emit = emit
        self.deadline = monotonic() + seconds
        self.remaining = min(5, budget)
        self.used = set()
        self.items = []

    def add(self, check, state, detail, source, url=None, points=0):
        self.publish(finding(check, state, detail, points, source, url))

    def publish(self, item):
        item["id"] = f"E{len(self.items)+1}"
        if self.gateway.mode == "synthetic":
            item["url"] = None
        if item["check"] == "sender" and self.sender:
            match = re.search(r"(?im)^[ \t]*(?:from|sender|reply-to):[^\n]*?@(" +
                              re.escape(self.sender) + r")(?=[>\s,;]|$)", self.message)
            if match:
                item["span"] = list(match.span(1))
        self.items.append(item)
        self.event("local", "evidence_added", item=item)

    def event(self, provider, stage, **extra):
        self.emit(dict(mode=self.gateway.mode, provider=provider, stage=stage, **extra))

    async def call(self, provider, stage, function, *args):
        start = monotonic()
        timeout = min(15, self.deadline - start)
        if timeout <= 0:
            raise TimeoutError
        self.event(provider, stage + "_started")
        future = asyncio.get_running_loop().run_in_executor(POOL, function, *args)
        result = await asyncio.wait_for(future, timeout)
        self.event(provider, stage + "_completed", elapsed_ms=round((monotonic()-start)*1000))
        return result

    async def fetch(self, provider, check, parse, target=None, fallback=False):
        if provider in self.used or self.remaining <= 0:
            self.add(check, "unavailable", "Execution budget exhausted.", provider)
            self.event(provider, "skipped")
            return None
        self.used.add(provider)
        self.remaining -= 1
        try:
            session = await self.call(provider, "discovery", self.gateway.discover, provider)
            data = await self.call(provider, "execution", self.gateway.execute, session,
                                   provider, self.employer, self.role, target, fallback)
            return parse(data)
        except Exception as exc:
            reason = "timeout" if isinstance(exc, TimeoutError) else "unavailable"
            self.event(provider, reason)
            self.add(check, "unavailable", "Check incomplete: " + reason, provider)
            return None

    def employer_match(self, body):
        e = self.employer
        if e not in EMPLOYERS:
            matches = {row["domain"] for row in body["companies"][:20]
                       if normalize(row["name"]) == normalize(e.brand)}
            self.candidate_hosts = {d for d in matches if candidate_domain(d)}
            if len(matches) == 1 and len(body["companies"]) < 20:
                domain = matches.pop()
                if candidate_domain(domain):
                    self.add("employer", "unverified", "Directory candidate: " + domain +
                             ". Ownership and affiliation need independent confirmation.", "companyenrich")
                    return domain
            self.add("employer", "unverified", "No unique eligible directory domain.", "companyenrich")
            return None
        for row in body["companies"][:20]:
            if normalize(row["name"]) == normalize(e.brand) and row["domain"] == e.domain:
                self.add("employer", "supported", e.brand + " matches " + e.domain,
                         "companyenrich")
                return
        self.add("employer", "unverified", "No matching company directory entry.", "companyenrich")

    def registry(self, body):
        matches = [r for r in body["data"] if normalize(
            r["attributes"]["entity"]["legalName"]["name"]) == normalize(self.employer.legal)]
        if len(body["data"]) < 5 and len(matches) == 1 and re.fullmatch("[A-Z0-9]{20}", matches[0]["id"]):
            row = matches[0]
            attrs = row["attributes"]
            url = "https://api.gleif.org/api/v1/lei-records/" + row["id"]
            if attrs["entity"]["status"] == "ACTIVE" and attrs["registration"]["status"] == "ISSUED":
                self.add("registry", "supported", self.employer.legal + " active, LEI issued.",
                         "gleif", url)
                return
            if attrs["entity"]["status"] == "INACTIVE":
                self.add("registry", "contradicted", "Exact-name entity marked inactive. "
                         "Check jurisdiction and identity.", "gleif", url)
                return
        self.add("registry", "unverified", "No unique active registration confirmed.", "gleif")

    def warnings(self, body):
        seen = set()
        for row in body["results"][:3]:
            url = link(row["url"])
            if url and not ("." + url.hostname).endswith("." + self.employer.domain) and (
                    normalize(self.employer.brand) in normalize(row["title"])):
                host = url.hostname.removeprefix("www.")
                if host not in seen and host not in getattr(self, "candidate_hosts", set()):
                    self.add("context", "unverified", "Public lead from " + host +
                             ". Check identity independently. This does not establish fraud.",
                             "tavily", row["url"])
                    seen.add(host)
        if not seen:
            self.add("context", "unverified", "No relevant external lead identified.", "tavily")

    def extraction(self, data, url):
        page = data["data"]
        meta = page["metadata"]
        if (data.get("success") is not True or meta.get("statusCode") != 200 or
                meta.get("sourceURL") != url or meta.get("url", url) != url):
            raise ValueError
        headings = re.findall(r"^# (.{1,160})$", page["markdown"], re.M)
        if (self.reference and len(headings) == 1 and
                normalize(headings[0]) in {normalize(r) for r in ROLES} and
                normalize(headings[0]) != normalize(self.role)):
            self.add("vacancy", "contradicted", "The same job reference has a different "
                     "title in the page heading. Verify directly.", "firecrawl", url, 25)
        elif len(headings) == 1 and normalize(headings[0]) == normalize(self.role):
            self.add("vacancy", "supported", self.role + " heading matches on the careers page. "
                     "Availability and sender remain unconfirmed.", "firecrawl", url)
        else:
            self.add("vacancy", "unverified", "No exact title heading confirmed.", "firecrawl", url)

    async def jobs(self):
        def first(body):
            for candidate in candidates(body, self.employer, self.role):
                if not self.reference or any(segment.casefold() == self.reference.casefold()
                                              for segment in link(candidate).path.split("/")):
                    return candidate
            return None

        provider = "exa"
        url = await self.fetch(provider, "vacancy", first)
        if not url:
            if not any(i["source"] == provider for i in self.items):
                self.add("vacancy", "unverified", "No usable Exa match.", provider)
            self.event("tavily", "fallback_to_careers_search")
            provider = "tavily"
            url = await self.fetch(provider, "vacancy", first, fallback=True)
        else:
            await self.fetch("tavily", "context", self.warnings)
        if not url:
            self.add("vacancy", "unverified", "No matching official listing confirmed.", provider)
            return
        match = "Title and reference match" if self.reference else "Related title"
        if self.employer not in EMPLOYERS:
            self.add("vacancy_search", "unverified", match + " on a candidate domain only.", provider, url)
        else:
            self.add("vacancy_search", "supported", match + " on a reviewed careers host.",
                     provider, url)
        try:
            request_for("firecrawl", self.employer, self.role, url)
        except Failure:
            self.add("vacancy", "unverified", "Page outside extraction policy.", "local")
            return
        await self.fetch("firecrawl", "vacancy", lambda body: self.extraction(body, url), url)

    async def unfamiliar(self, sender):
        domain, _ = await asyncio.gather(
            self.fetch("companyenrich", "employer", self.employer_match),
            self.fetch("gleif", "registry", self.registry))
        if domain:
            self.employer = Employer(self.employer.brand, self.employer.legal, domain,
                                     (domain, "careers." + domain, "jobs." + domain))
            candidate = sender_check(sender, self.employer)
            if candidate["points"] == 10:
                self.publish(candidate)
            elif candidate["state"] == "suspicious":
                self.add("sender", "suspicious", "Possible lookalike of an unverified directory "
                         "candidate. Verify the sender independently.", "local")
            else:
                self.add("sender", "unverified", "Directory evidence cannot authenticate this sender.", "local")
        else:
            self.publish(sender_check(sender, None))
        if domain and self.role:
            await self.jobs()
        else:
            if not domain:
                self.event("tavily", "identity_research")
            if not self.dated:
                self.add("vacancy", "unverified", "Need a unique candidate domain and specific role.", "local")
            await self.fetch("tavily", "context", self.warnings)

    async def run(self, company, title, domain="", message="", reference="", confirmed=None, historical=False):
        self.message, self.sender = message, domain
        date_span = dated_message(message)
        self.dated = historical or date_span
        title = "" if self.dated else occupation(title)
        self.reference = reference
        self.employer, self.role = lookup(company, title)
        if confirmed is not None:
            fields = public_fields(company, title)
            if fields != confirmed:
                raise ValueError
            self.employer = self.employer or Employer(fields["company"], fields["legal"], "", ())
            self.role = fields["title"] or None
        elif self.gateway.mode == "synthetic" and title:
            self.role = title
        self.event("local", "analysis_completed")
        if self.dated:
            skipped = finding("vacancy", "unverified", "Old or uncertain email date. Current "
                                 "vacancies cannot verify this offer. Check archived records.")
            if date_span:
                skipped["span"] = list(date_span)
            self.publish(skipped)
        for item in indicators(message):
            self.publish(item)
        if self.employer and self.employer not in EMPLOYERS:
            await self.unfamiliar(domain)
        else:
            self.publish(sender_check(domain, self.employer))
            if self.employer:
                if self.role:
                    job_step = self.jobs()
                else:
                    if not self.dated:
                        self.add("vacancy", "unverified", "No specific role supplied.", "local")
                    job_step = self.fetch("tavily", "context", self.warnings)
                await asyncio.gather(
                    self.fetch("companyenrich", "employer", self.employer_match),
                    self.fetch("gleif", "registry", self.registry), job_step)
            else:
                self.add("employer", "unverified", "No matching demo employer. Local checks only.", "local")
        return report(self.items, self.gateway.mode)
