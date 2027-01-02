"""One transient investigation. All network work runs off the event loop."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
import re
import socket
import sqlite3
import ssl

from .assessment import EMPLOYERS, Employer, public_fields, ROLES, finding, indicators, lookup, normalize, report, sender_check
from .assessment import public_term, research_fields, contextual_items, contextual_risks
from .context import enrich
from .mcp import Failure, GatewayFailure
from .usage import Denied, ledger_error
from .ingestion import extract
from .brief import summarize
from .case import ReviewedCase
from .context import dated_message, occupation, archive_year
from .providers import candidate_domain, candidates, link, request_for
from .opportunity import objectives, PARTNER, CERT, STIPEND, PLACEMENT, COST
from .research import compare, excerpt, clean, publisher
from .providers import normalize_body, PARTNER_DOMAINS, approved_page, PublicPage
from .opportunity import followup_topics, PROGRAM, NON_WORK

POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="produck")


class Investigation:
    def __init__(self, gateway, emit, seconds=45, budget=10):
        self.gateway = gateway
        self.emit = emit
        self.deadline = monotonic() + seconds
        self.remaining = min(12, budget)
        self.compact = self.remaining <= 4
        self.requests = set()
        self.failed = set()
        self.trace = []
        self.attempts = {}
        self.links = {}
        self.directory = None
        self.publications={}
        self.route_references={}
        self.discovered_routes=set()
        self.quotations={}
        self.candidate_hosts = set()
        self.partners = []
        self.used = set()
        self.completed = set()
        self.items = []
        self.plan = {}
        self.diagnostics = {}

    def add(self, check, state, detail, source, url=None, points=0):
        self.publish(finding(check, state, detail, points, source, url))

    def publish(self, item):
        item["id"] = f"E{len(self.items)+1}"
        if item["check"] == "vacancy" and item["state"] == "contradicted" and item["url"]:
            item.update(rule="listing_conflict", basis="Reference match and conflicting official page heading")
        if item.get("url"):
            value=item["url"]
            parsed=link(value)
            if parsed:
                self.links.setdefault(item["source"],set()).add(value)
                host=parsed.hostname
                item["publisher"]=host
                owner=publisher(host,value)
                reviewed=bool((owner and approved_page(PublicPage(value,owner),self.employer))
                              or (item["source"]=="gleif" and host=="api.gleif.org"
                                  and re.fullmatch(r"/api/v1/lei-records/[A-Z0-9]{20}",parsed.path)))
                key=(item["check"],item["state"],host,parsed.path.rstrip("/"))
                prior=self.publications.setdefault(key,item["id"])
                quote=normalize(item.get("excerpt",""))
                if prior==item["id"] and len(quote)>=40:
                    prior=self.quotations.setdefault((item["check"],item["state"],quote),item["id"])
                if prior!=item["id"]:
                    item["repeats"]=prior
                if not reviewed:
                    item["url"]=None
            else:
                item["url"]=None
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
        if provider in self.attempts and stage not in ("skipped","identity_research","fallback_to_careers_search"):
            extra["attempt"]=self.attempts[provider]
        self.emit(dict(mode=self.gateway.mode, provider=provider, stage=stage, **extra))

    async def call(self, provider, stage, function, *args):
        permit = getattr(self.gateway, "permit", None)
        if permit:
            permit.progress(provider, "worker_queue")
        start = monotonic()
        timeout = min(15, self.deadline - start)
        if timeout <= 0:
            raise TimeoutError
        self.event(provider, stage + "_started", phase=self.plan[provider])
        def worker():
            if permit:
                permit.progress(provider, "initialization" if stage == "discovery" else "execution")
            return function(*args)
        future = asyncio.get_running_loop().run_in_executor(POOL, worker)
        try:
            result = await asyncio.wait_for(future, timeout)
        except (TimeoutError, asyncio.CancelledError):
            permit = getattr(self.gateway, "permit", None)
            if permit:
                permit.stop(provider)
            raise
        self.event(provider, stage + "_completed", elapsed_ms=round((monotonic()-start)*1000))
        return result

    async def fetch(self, provider, check, parse, target=None, fallback=False):
        signature = (provider,target,fallback)
        if signature in self.requests or provider in self.failed:
            return None
        self.requests.add(signature)
        if self.remaining <= 0:
            self.diagnostics[provider] = "skipped · budget"
            self.plan[provider] = "Skipped because the execution budget was exhausted."
            self.add(check, "unavailable", "Execution budget exhausted.", provider)
            self.event(provider, "skipped")
            return None
        if provider == "tavily" and self.dated and not fallback and not target:
            target = self.approved_year or "archive"
        self.plan[provider] = {
            "companyenrich": "Compare the employer name with directory domains.",
            "gleif": "Check for a unique active legal entity.",
            "exa": "Look for the reviewed role on careers hosts.",
            "tavily": ("Search for a listing after no usable Exa match." if fallback else
                       "Look for historical recruitment advisories." if self.dated else
                       "Check registration leads and recruitment fraud advisories." if not self.employer.domain else
                       "Look for independent and employer recruitment warnings."),
            "firecrawl": "Compare the approved listing heading with the claimed role.",
        }[provider]
        if target=="identity":
            self.plan[provider]="Directory lookup failed. Search public employer and role terms without assuming a domain."
        if isinstance(target, tuple):
            earlier=any(step["provider"]==provider for step in self.trace)
            self.plan[provider] = ("Follow up on unresolved claims · " if earlier else "Research ") + target[0] + "."
        if isinstance(target,PublicPage):
            self.plan[provider]="Inspect independently discovered publication on "+link(target.url).hostname
        if isinstance(target,tuple) and len(target)==6:
            self.plan[provider]+=" Program location · "+target[5]
        if isinstance(target,tuple) and len(target)==4:
            self.plan[provider]+=" Search domain · "+target[3]
        if isinstance(target,tuple) and len(target)==5:
            self.plan[provider]+=" Partner · "+target[3]
        started=monotonic()
        self.attempts[provider]=len(self.trace)+1
        entry=dict(provider=provider, attempt=self.attempts[provider], purpose=self.plan[provider], status="pending")
        self.trace.append(entry)
        self.used.add(provider)
        self.remaining -= 1
        phase = "discovery"
        try:
            session = await self.call(provider, "discovery", self.gateway.discover, provider)
            phase = "execution"
            data = await self.call(provider, "execution", self.gateway.execute, session,
                                   provider, self.employer, self.role, target, fallback)
            phase = "response_validation"
            entry["transport"]="complete"
            data=normalize_body(provider,data)
            key={"companyenrich":"companies","gleif":"data","exa":"results","tavily":"results"}.get(provider)
            count=len(data[key]) if key else 1
            self.links[provider]=set()
            before=len(self.items)
            result = parse(data)
            added=[i for i in self.items[before:] if i["source"]==provider]
            states={i["state"] for i in added}
            outcome=("contradiction" if "contradicted" in states else "evidence" if "supported" in states else "inconclusive")
            entry.update(status="valid response", outcome=outcome, returned=count,
                         relevant=len(self.links[provider]),
                         findings=sum(i["state"] in ("supported","contradicted") for i in added))
            self.event(provider,"response_checked",phase=f"{count} records · {entry['relevant']} relevant links · {entry['findings']} claim findings")
            self.completed.add(provider)
            return result
        except Exception as exc:
            reason = "timeout" if isinstance(exc, TimeoutError) else "unavailable"
            permit = getattr(self.gateway, "permit", None)
            if permit and phase != "response_validation":
                phase = permit.phases.get(provider, phase)
            if isinstance(exc, GatewayFailure):
                phase = exc.category
            elif isinstance(exc, Denied):
                phase = "budget" if exc.args == (403,) else "blocked_dispatch"
            elif isinstance(exc, sqlite3.Error):
                phase = ledger_error(exc)
            elif isinstance(exc, socket.gaierror):
                phase = "dns"
            elif isinstance(exc, ssl.SSLError):
                phase = "tls"
            self.failed.add(provider)
            entry.update(status=reason,phase=phase)
            self.diagnostics[provider] = reason + " · " + phase
            self.event(provider, reason, phase=phase)
            self.add(check, "unavailable", "Check incomplete · " + self.diagnostics[provider], provider)
            return None
        finally:
            entry["elapsed_ms"]=round((monotonic()-started)*1000)
            self.attempts.pop(provider,None)

    def employer_match(self, body):
        e = self.employer
        if e not in EMPLOYERS:
            rows = body["companies"][:20]
            matches = {row["domain"] for row in rows
                       if normalize(row["name"]) == normalize(e.brand)}
            self.candidate_hosts = {d for d in matches if candidate_domain(d)}
            # A second legal name sharing the brand can indicate a different entity.
            others = any(normalize(row["name"]) != normalize(e.brand) and
                         normalize(row["name"]).startswith(normalize(e.brand) + " ")
                         for row in rows)
            if not others and len(matches) == 1 and len(body["companies"]) < 20:
                domain = matches.pop()
                if candidate_domain(domain):
                    self.add("employer", "unverified", "Directory candidate: " + domain +
                             ". Ownership and affiliation need independent confirmation.", "companyenrich")
                    self.directory=domain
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
        self.add("registry", "unverified", "No unique active LEI confirmed. Many organizations have no LEI.", "gleif")

    def warnings(self, body):
        leads = {}
        brand = normalize(self.employer.brand)
        for row in body["results"][:6]:
            if not isinstance(row, dict):
                continue
            url, title = link(row.get("url")), row.get("title")
            if not url or not isinstance(title, str) or len(title) > 300:
                continue
            title = normalize(title+" "+excerpt(row)[:900])
            if not re.search(r"(?<!\w)" + re.escape(brand) + r"(?!\w)", title):
                continue
            host = url.hostname.removeprefix("www.")
            official = self.employer in EMPLOYERS and host in {
                self.employer.domain, *self.employer.careers}
            if official:
                self.hiring_policy(excerpt(row),row["url"],"tavily")
            identity = not self.employer.domain and not self.dated and not re.search(
                r"\b(?:scams?|fraud|phishing|impersonation)\b",title)
            if identity:
                if host in getattr(self, "candidate_hosts", set()) or not re.search(
                        r"\b(?:profile|registration|registry|company)\b", title):
                    continue
                kind = "Company profile"
            else:
                if not (re.search(r"\b(?:jobs?|employment|hiring|recruitment|recruiting|internships?)\b", title)
                        and re.search(r"\b(?:scams?|fraud|fake|phishing|impersonation|fraudulent)\b", title)):
                    continue
                if official:
                    kind = "Employer"
                elif host.endswith((".gov", ".gov.in", ".gov.uk", ".gov.au")):
                    kind = "Government domain"
                elif host.endswith((".edu", ".edu.in", ".ac.in", ".ac.uk", ".edu.au")):
                    kind = "Academic domain"
                else:
                    continue
            detail = kind + " lead from " + host + ". "
            years = set(re.findall(r"\b(?:19|20)\d{2}\b", title))
            same = self.year and years == {self.year}
            if self.dated:
                detail += ("Title mentions the message year. " if same else
                           "Timing unresolved. Check the original publication date. ")
            topics = []
            for label, pattern, topic in [
                ("Upfront fee request", r"\b(?:fees?|payment|deposit)\b", "payment"),
                ("Credential request", r"\b(?:otp|password|credentials?)\b", "credentials"),
                ("Request to move off official channels", r"\b(?:whatsapp|telegram)\b", "private messaging")]:
                if any(i["detail"] == label for i in self.items) and re.search(pattern, title):
                    topics.append(topic)
            if topics:
                detail += "Shared topics with the message include " + ", ".join(topics) + ". "
            detail += "Verify the publisher. A similar report cannot confirm this specific offer."
            rank = (bool(same), official, len(topics))
            if host not in leads or rank > leads[host][0]:
                leads[host] = (rank, detail, row["url"],clean(row["title"]),clean(excerpt(row))[:340])
        for _, detail, url, title, quote in sorted(leads.values(), reverse=True):
            self.publish(dict(finding("context","unverified",detail,source="tavily",url=url),
                              title=title,excerpt=quote,authority="lead"))
        if not leads:
            self.add("context", "unverified", "No relevant lead in returned results. Coverage is limited.", "tavily")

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
            if self.reference and "compensation" in self.objectives:
                from .language import economics
                pay = self.info["economics"].get("pay")
                listing = economics(page["markdown"][:8000],{}).get("pay")
                if (pay and listing and pay["frequency"] and
                        all(pay[k]==listing[k] for k in ("amount","frequency","currency"))):
                    self.publish(dict(finding("compensation","supported",
                        "Published amount and frequency match for this reference. Individual terms may differ.",
                        source="firecrawl",url=url),authority="organizer"))
            self.publish(dict(finding("vacancy","supported",self.role+" heading matches on the careers page. "
                         "Availability and sender remain unconfirmed.",source="firecrawl",url=url),
                         title=clean(headings[0]),excerpt=clean(headings[0]),authority="organizer"))
            self.hiring_policy(page["markdown"][:24000],url,"firecrawl")
        else:
            self.add("vacancy", "unverified", "No exact title heading confirmed.", "firecrawl", url)

    def hiring_policy(self,text,url,provider):
        if self.employer not in EMPLOYERS or self.dated or publisher(link(url).hostname)!=self.employer.brand:
            return
        if not any(i.get("rule")=="payment" for i in self.items):
            return
        for sentence in re.split(r"[.!?;\n]",text):
            if len(sentence)>480 or not re.search(r"(?i)\b(?:recruit\w*|hiring|applicants?|candidates?|job offers?|interviews?)\b",sentence):
                continue
            if re.search(r"(?i)\b(?:never|do not|does not|will not)\b.{0,55}\b(?:charge|request|ask|require)\b.{0,55}\b(?:fees?|payments?|money|pay)\b",sentence):
                self.publish(dict(finding("payment_policy","contradicted",
                    "The published recruitment policy conflicts with the payment request. Check the date and region.",
                    source=provider,url=url),excerpt=clean(sentence)[:480],authority="organizer"))
                return

    def leads(self, body, provider):
        if not self.employer.brand:
            from .research import mentions
            found=False
            for row in body["results"][:5]:
                if not isinstance(row,dict):
                    continue
                url=link(row.get("url"))
                title=row.get("title","")
                if not url or not isinstance(title,str) or not mentions(title+" "+excerpt(row),self.public_subject):
                    continue
                found=True
                self.publish(dict(finding("context","unverified","Matches the reviewed subject. Publisher and organization remain unresolved.",
                                          source=provider,url=row["url"]),title=clean(title)[:180],excerpt=clean(excerpt(row))[:320],authority="lead"))
            if not found:
                self.add("context","unverified","No relevant match for the reviewed subject.",provider)
            return
        if not self.program and provider=="tavily":
            return self.warnings(body)
        rows=body["results"]
        if not isinstance(rows,list):
            raise ValueError
        ranked={}
        for row in rows[:6]:
            if not isinstance(row,dict):
                continue
            if not self.program:
                url,title=link(row.get("url")),row.get("title")
                if url and isinstance(title,str) and len(title)<=250 and re.search(
                        r"(?i)\b(?:company|organization|official|website|about|careers|recruitment)\b",title) and re.search(
                        r"(?<!\w)"+re.escape(normalize(self.employer.brand))+r"(?!\w)",normalize(title)):
                    lead=finding("employer","unverified","Organization lead · "+url.hostname+
                                 ". Verify domain ownership independently.",source=provider,url=row["url"])
                    lead.update(title=clean(title)[:180],excerpt=clean(excerpt(row))[:360])
                    self.publish(lead)
                    return
                continue
            for item in compare(self,row,provider):
                # Keep contrary sources. Collapse repetitions within a claim and authority class.
                key=(item["check"],item["state"],item["authority"],item["url"])
                ranked.setdefault(key,item)
        if not ranked:
            self.add("context" if self.program else "employer","unverified",
                     "No relevant public lead returned.",provider)
        for item in ranked.values():
            if not any(all(old.get(k)==item.get(k) for k in ("source","check","url","state","excerpt")) for old in self.items):
                self.publish(item)

    def program_page(self, body, page):
        data=body["data"]
        meta=data["metadata"]
        if (body.get("success") is not True or meta.get("statusCode")!=200 or
                meta.get("sourceURL",page.url)!=page.url or not (meta.get("sourceURL") or meta.get("url")) or
                not approved_page(PublicPage(meta.get("url",page.url),page.owner),self.employer) or
                not isinstance(meta.get("redirects",[]),list) or
                any(not approved_page(PublicPage(u,page.owner),self.employer) for u in meta.get("redirects",[])) or not isinstance(data.get("markdown"),str)):
            raise ValueError
        rows=compare(self,dict(url=meta.get("url",page.url),title=meta.get("title") or "",markdown=data["markdown"],
                               publishedDate=meta.get("publishedTime")),"firecrawl")
        for row in rows:
            self.publish(row)
        if not rows:
            self.add("context","unverified","No comparable claims on approved page.","firecrawl",page.url)

    def reconcile_routes(self):
        # A reviewed publisher can direct readers to a specific outside page.
        # No host is added to the crawler policy or trusted for unrelated claims.
        for url, proof in self.route_references.items():
            if url in self.discovered_routes:
                self.publish(proof)
                break

    async def public_research(self, research):
        name=research.get("program") or (research.get("title","") if not self.employer.brand else "")
        objective=research["reviews"]
        focus={PARTNER:"partnerships",CERT:"certification",STIPEND:"compensation",
               PLACEMENT:"placement",COST:"fees"}.get(objective)
        if "alternative" in research and any(i["check"]==focus and i["state"]=="supported"
                                             for i in self.items):
            objective=research["alternative"]
        target=(objective,name,self.approved_year or "")
        if objective==PARTNER and self.partner and self.partner!=self.employer.brand:
            target+=(self.partner,research.get("publication",""))
        await self.fetch("tavily","context",lambda body:self.leads(body,"tavily"),target)
        if not self.program or not self.employer.brand:
            self.plan["firecrawl"]="Skipped. Organization leads alone do not authorize page extraction."
            return
        if self.dated:
            self.plan["firecrawl"]="Skipped. Current pages cannot establish historical terms."
            return

        def unresolved(key):
            if key=="channel" and self.discovered_routes.intersection(self.route_references):
                return False
            return key in self.objectives and not any(i["check"]==key and i["state"] in
                ("supported","contradicted") for i in self.items)

        async def follow(provider, topic, extra=()):
            if self.remaining and monotonic()<self.deadline:
                await self.fetch(provider,"context",lambda body:self.leads(body,provider),
                                 (topic,name,"")+extra)

        async def inspect_page():
            if "firecrawl" in self.failed or sum(t["provider"]=="firecrawl" for t in self.trace)>=2:
                return
            for page in sorted(self.pages,key=lambda p:(p.owner!=self.employer.brand,-self.page_priority.get(p,0),p.url)):
                if (self.remaining and ("firecrawl",page,False) not in self.requests
                        and any(unresolved(k) for k in self.objectives if k not in ("sender","registry","employer"))):
                    await self.fetch("firecrawl","context",lambda body:self.program_page(body,page),page)
                    break

        async def investigate_terms():
            from .providers import PUBLIC_HOSTS
            sites=research.get("sites","").split(", ")
            domain=next((s for s in sites if s and normalize(PUBLIC_HOSTS.get(s,"")).removesuffix(" university")
                         ==normalize(self.employer.brand).removesuffix(" university")),
                        self.employer.domain or self.directory)
            scope=(domain,) if domain else ()
            # A directory candidate is a search scope only. Re-evaluate the gaps after every reply.
            count=0
            if self.directory and unresolved("program"):
                await follow("exa",PROGRAM,(self.directory,))
                count+=1
            for topic,keys in followup_topics(self.info):
                if count>=(2 if self.info["kind"] in NON_WORK else 3) or not self.remaining or "exa" in self.failed:
                    break
                if not any(unresolved(k) for k in keys):
                    continue
                if topic==research["research"] and (not scope or self.pages):
                    continue
                if topic==objective and not scope and "tavily" in self.completed:
                    continue
                await follow("exa",topic,scope)
                count+=1
                await inspect_page()

        async def investigate_partners():
            domains={**PARTNER_DOMAINS,**{e.brand:e.domain for e in EMPLOYERS}}
            for partner in self.partners:
                if partner!=self.partner and unresolved("Partner · "+partner):
                    await follow("tavily",PARTNER,(partner,domains.get(partner,"")))

        await inspect_page()
        if self.info["kind"] in NON_WORK:
            await inspect_page()
        await asyncio.gather(investigate_terms(),investigate_partners())
        await inspect_page()
        if unresolved("fees") and COST in research.get("followups","") and objective!=research.get("alternative"):
            await follow("tavily",COST)
        self.reconcile_routes()
        if "firecrawl" not in self.used:
            self.plan["firecrawl"]="Skipped. No independently discovered eligible publication within budget."

    async def jobs(self):
        def unique_listing(body):
            matches = set()
            for candidate in candidates(body, self.employer, self.role):
                if candidate.casefold() in self.message.casefold():
                    continue
                path = link(candidate).path
                if not self.reference or re.search(
                        r"/(?:job|jobs|details|results)/" + re.escape(self.reference) +
                        (r"(?=-|/|$)" if link(candidate).hostname == "www.google.com" else r"(?=/|$)"),
                        path, re.I):
                    matches.add(candidate)
            if len(matches) > 1:
                self.add("vacancy", "unverified", "Multiple listings match. Confirm the exact job ID.", provider)
                return False
            return next(iter(matches), None)

        provider = "exa"
        url = await self.fetch(provider, "vacancy", unique_listing)
        if url is None:
            if not any(i["source"] == provider for i in self.items):
                self.add("vacancy", "unverified", "No usable Exa match.", provider)
            self.event("tavily", "fallback_to_careers_search")
            provider = "tavily"
            url = await self.fetch(provider, "vacancy", unique_listing, fallback=True)
            if self.remaining and any(i.get("rule") in ("payment","identity","channel","lookalike") for i in self.items):
                await self.fetch("tavily","context",self.warnings)
        elif self.remaining>1 or not url:
            await self.fetch("tavily", "context", self.warnings)
        else:
            self.plan["tavily"]="Skipped to reserve the last execution for listing verification."
        if url is False:
            return
        if not url:
            reason = ("No exact title and job reference match. " if self.reference else
                      "No exact title match. ")
            self.add("vacancy", "unverified", reason + "No page selected for verification.", provider)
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
        if self.compact and self.role:
            self.plan["gleif"]="Skipped to prioritize identifying the employer and verifying the role."
            domain=await self.fetch("companyenrich","employer",self.employer_match)
        else:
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
            if not domain and not self.dated:
                self.event("tavily", "identity_research")
            if not self.dated:
                self.add("vacancy", "unverified", "Need a unique candidate domain and specific role.", "local")
            if not domain and self.role and not self.candidate_hosts and not self.dated:
                await asyncio.gather(
                    self.fetch("tavily","context",self.warnings),
                    self.fetch("exa","employer",lambda body:self.leads(body,"exa"),"identity"))
            else:
                await self.fetch("tavily", "context", self.warnings)

    async def run(self, company, title, domain="", message="", reference="", confirmed=None, historical=False, suggestions=None):
        self.message = message
        date_span = dated_message(message)
        self.dated = historical or date_span
        self.year = archive_year(message)
        self.approved_year = None
        claims = extract(message)
        case=ReviewedCase.read(company,title,domain,reference,message,claims["opportunity"])
        company,title,domain,reference=case.company,case.title,case.domain,case.reference
        self.sender=domain
        info=case.info
        self.program = info["program"]
        self.info = info
        self.objectives = objectives(info)
        if self.program and not domain and "sender" in self.objectives:
            self.objectives.remove("sender")
        self.pages = set()
        self.page_priority={}
        self.partner = None
        spans = enrich(message, dict(claims, fields=dict(claims["fields"])), suggestions)["spans"]
        research = None
        simulated = confirmed is None and self.gateway.mode == "synthetic" and public_term(company)
        if (confirmed and "research" in confirmed) or (
                simulated and (self.program or self.dated or not occupation(title))):
            research = research_fields(company, title, message, self.dated, bool(confirmed and "partner" in confirmed),info=info)
        reviewed = dict(company=company, title=occupation(title), domain=domain, reference=reference)
        conflicts = set(claims["ambiguous"]) & reviewed.keys()
        for key, value in reviewed.items():
            raw = claims["fields"].get(key)
            if raw and value and normalize(value) != normalize(raw):
                if key == "company" and lookup(raw, "")[0] and lookup(raw, "")[0] == lookup(value, "")[0]:
                    continue
                conflicts.add(key)
        title = "" if self.dated else occupation(title)
        self.reference = reference
        self.employer, self.role = lookup(company, title)
        if confirmed is not None:
            fields = research or public_fields(company, title)
            if "year" in confirmed:
                if not self.year:
                    raise ValueError
                fields["year"] = self.year
                self.approved_year = self.year
            if fields != confirmed:
                raise ValueError
            self.employer = self.employer or Employer(fields["company"], fields["legal"], "", ())
            self.role = fields["title"] or None
        elif self.gateway.mode == "synthetic" and title:
            self.role = title
        if research:
            self.employer = self.employer or Employer(research["company"], research["legal"], "", ())
            self.role = None
            self.program_name = research.get("program")
            self.public_subject=self.program_name or research.get("title","")
            self.partner = research.get("partner")
            self.partners = ([self.partner] if self.partner else []) + (research.get("partners") or "").split(", ")
            self.partners = [p for p in self.partners if p and p!=self.employer.brand]
            if len(self.partners)>1:
                self.objectives.remove("partnerships")
                self.objectives.extend("Partner · "+p for p in self.partners)
        self.event("local", "analysis_completed")
        for field in case.ignored:
            self.add("message","unverified","Skipped unusable "+field+". Other checks remain available.","local")
        for key in sorted(conflicts):
            self.add("message", "unverified", "Conflicting or edited " + key +
                     " claims. Evidence applies only to reviewed details.", "local")
        if self.dated:
            skipped = finding("context" if self.program else "vacancy", "unverified", "Old or uncertain email date. Current "
                                 "vacancies cannot verify this offer. Check archived records.")
            if date_span:
                skipped["span"] = list(date_span)
            self.publish(skipped)
        local = list(indicators(message))
        local.extend(contextual_risks(message,info,spans,local))
        if self.employer in EMPLOYERS and not any(i.get("rule")=="channel" for i in local):
            for candidate in re.finditer(r"(?i)\bhttps?://([a-z0-9.-]+)(?=/|\s|$)",message):
                prefix=re.split(r"[.!?;\n]",message[max(0,candidate.start()-100):candidate.start()])[-1]
                if (not re.search(r"(?i)\b(?:apply|application|payment|register|verification|upload|submit|onboarding)\b",prefix)
                        or re.search(r"(?i)\b(?:not|never|avoid|fake|scam|beware)\b",prefix)):
                    continue
                host=candidate[1].lower()
                if link("https://"+host) and sender_check(host,self.employer).get("rule")=="lookalike":
                    from .assessment import WEIGHTS
                    local.append(dict(finding("message","suspicious",
                        "Application link resembles the employer but uses a different domain.",
                        WEIGHTS["channel"],"local message"),rule="channel",span=list(candidate.span(1))))
                    break
        upfront = any(i.get("rule") == "payment" for i in local)
        if upfront and company and not self.program and not self.dated:
            self.objectives.append("payment_policy")
        context = list(contextual_items(message, info, spans, upfront))
        # A guaranteed job may trigger both selection and paid placement.
        # Keep the more specific rule when both refer to the same promise.
        placement = next((i for i in context if i.get("rule") == "paid_placement"), None)
        for item in local:
            if placement and item.get("rule") == "selection" and (
                    item["span"][0] < placement["span"][1] and placement["span"][0] < item["span"][1]):
                continue
            self.publish(item)
        for item in context:
            self.publish(item)
        if self.gateway.mode == "local":
            if domain or "sender" in self.objectives:
                self.publish(sender_check(domain, self.employer))
            self.add("context", "unavailable", "Rules only. No public records or listings checked.", "local")
            self.plan.update(dict.fromkeys(("companyenrich", "gleif", "exa", "tavily", "firecrawl"),
                                           "Skipped in local-only analysis."))
        elif research:
            if "registry" not in self.objectives:
                self.plan["gleif"]="Skipped. A legal entity identifier cannot confirm program terms."
            if domain or "sender" in self.objectives:
                self.publish(sender_check(domain, self.employer if self.employer in EMPLOYERS else None))
            if not self.dated and not self.program:
                self.add("vacancy","unverified","Public research cannot authenticate an individual offer.","local")
            target=(research["research"],research.get("program",""),"")
            if research.get("region"):
                target+=("","",research["region"])
            initial=[]
            if not company:
                self.plan["companyenrich"]=self.plan["gleif"]="Skipped. No single organization was reviewed."
                self.add("employer","unverified","No reviewed organization. Search results are discovery leads only.","local")
                if not self.program:
                    target=(research["research"],title,"")
            elif info["kind"] in NON_WORK or (self.compact and self.program_name):
                self.plan["companyenrich"]="Skipped. Research the organizer’s publications directly."
            else:
                initial.append(self.fetch("companyenrich","employer",self.employer_match))
            if self.compact and self.program_name:
                self.plan["gleif"]="Skipped to prioritize public program terms and application routes."
            elif company and "registry" in self.objectives:
                initial.append(self.fetch("gleif","registry",self.registry))
            initial.insert(0,self.fetch("exa","context",lambda body:self.leads(body,"exa"),target))
            await asyncio.gather(*initial)
            await self.public_research(research)
        elif self.employer and self.employer not in EMPLOYERS:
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
                if self.compact and self.role:
                    await job_step
                    for provider,check,parse in (("companyenrich","employer",self.employer_match),
                                                  ("gleif","registry",self.registry)):
                        if self.remaining:
                            await self.fetch(provider,check,parse)
                        else:
                            self.plan[provider]="Skipped to prioritize the reviewed vacancy."
                else:
                    await asyncio.gather(
                        self.fetch("companyenrich", "employer", self.employer_match),
                        self.fetch("gleif", "registry", self.registry), job_step)
            else:
                self.add("employer", "unverified", "No matched employer. Local checks only.", "local")
                if not self.dated:
                    self.add("vacancy", "unverified", "A reviewed employer is needed to scope vacancy checks.", "local")
        if not research and self.employer and not any(i["check"] == "context" for i in self.items):
            self.add("context", "unverified", "Advisory search skipped. Tavily was reserved "
                     "for the vacancy fallback.", "local")
        skipped = "Skipped because no employer was matched."
        for provider in ("companyenrich", "gleif", "exa", "tavily", "firecrawl"):
            reason = skipped
            if self.employer:
                if self.dated:
                    reason = "Skipped because current vacancies cannot verify dated correspondence."
                elif not self.role:
                    reason = "Skipped because no specific occupation was supplied."
                elif not self.employer.domain:
                    reason = "Skipped because the directory did not identify a unique domain."
                else:
                    reason = "Skipped because no eligible listing passed the extraction policy."
            self.plan.setdefault(provider, reason)
        result = report(self.items, self.gateway.mode, conflicts, program=self.program, message_length=len(message),
                        objectives=self.objectives, course=info["kind"]=="Standalone educational course")
        for provider in self.plan:
            if provider in self.completed and provider not in self.failed:
                states = {item["state"] for item in self.items if item["source"] == provider}
                self.diagnostics[provider] = ("completed · contradiction" if "contradicted" in states else
                                              "completed · evidence" if "supported" in states
                                              else "completed · inconclusive")
            self.diagnostics.setdefault(provider, "skipped")
            attempts=[step for step in self.trace if step["provider"]==provider]
            if len(attempts)>1:
                self.diagnostics[provider]=" · ".join(
                    f"#{step['attempt']} "+step.get("outcome",step["status"]+" "+step.get("phase",""))
                    for step in attempts)
        supported=set(self.objectives)-set(result["unresolved"])
        contradictions={i["check"] for i in self.items if i["state"]=="contradicted"}
        if (self.program and "program" in supported and not contradictions
                and result["risk"]=="Inconclusive"
                and any(i.get("authority")=="organizer" and i["check"]=="program"
                        and i["state"]=="supported" for i in self.items)):
            route="Enrollment" if info["kind"]=="Standalone educational course" else "Application"
            if "channel" in supported:
                result["headline"]="Program and "+route.lower()+" route supported · Sender unverified"
            elif "channel" in result["unresolved"]:
                result["headline"]="Program supported · "+route+" route unverified"
        if contradictions:
            summary="Conflicting evidence needs review. Compare the cited statements before proceeding."
        elif self.gateway.mode=="local":
            summary="Local analysis only. No external claims were checked."
        elif self.program:
            summary=("The organizer describes this program." if "program" in supported else
                     "The specific program remains unverified.")
            if "channel" in supported:
                summary+=" The published route matches. This does not authenticate the sender or an individual offer."
            elif "channel" in self.objectives:
                summary+=" The application or enrollment route remains unconfirmed."
            if "conditional" in result["unresolved"]:
                summary+=" It is unclear whether paying for training is required for work."
        elif "vacancy" in supported:
            summary="A listing matches the reviewed role. Verify who sent the offer separately."
        else:
            summary="The specific vacancy remains unverified."
        if "channel" not in supported and ("employer" in supported or "registry" in supported):
            summary+=" Organization records do not authenticate a sender."
        result["summary"]=summary
        result.update(summarize(result,info,domain,bool(self.dated)))
        result["inputNotes"]=["Ignored unsupported "+field+"." for field in case.ignored]
        summary=result["summary"]
        if self.gateway.mode=="synthetic":
            summary="Simulated findings. "+summary
        return dict(result, summary=summary, trace=self.trace, economics=info["economics"], diagnostics=self.diagnostics, providers=self.plan, opportunity=info["kind"], historical=bool(self.dated),
                    program=self.program)
