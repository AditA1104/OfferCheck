"""Bounded local comparison of claims with public evidence. Never execute page text."""
from datetime import date
import re

from .assessment import EMPLOYERS, normalize, finding
from .providers import link, PublicPage, approved_page, PUBLIC_HOSTS, PUBLIC_PAGES
from .language import economics
from .opportunity import FREE_ACCESS, OPTIONAL_CERT

# Additional authorities must be reviewed outside case processing. No directory
# candidate, user domain or model output can populate these maps.
PUBLISHERS = {}  # exact hostname -> reviewed organization
ACCREDITORS = {}  # exact hostname -> reviewed issuer or accreditation authority
def cue_summary(body):
    patterns = (("fees",r"fees?|tuition|cost"),("refunds",r"refund\w*"),("stipend",r"stipend"),
                ("eligibility",r"eligible|eligibility"),("certification",r"certifi\w*|accredit\w*"),
                ("partnerships",r"partner\w*|affiliat\w*"),("placement",r"placement"),
                ("application",r"application|apply|contact"))
    return [label for label,pattern in patterns if re.search(r"\b(?:"+pattern+r")\b",body,re.I)]


def mentions(text, value):
    return bool(value and re.search(r"(?<!\w)"+re.escape(normalize(value))+r"(?!\w)",normalize(text)))


def publisher(host, url=None):
    for _,owner,publication in PUBLIC_PAGES:
        if url==publication and link(publication).hostname==host:
            return owner
    return PUBLISHERS.get(host) or PUBLIC_HOSTS.get(host) or next((e.brand for e in EMPLOYERS
        if host in (e.domain,"www."+e.domain)),None)


def publication_date(row):
    raw = row.get("publishedDate",row.get("published_date"))
    if not isinstance(raw,str):
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def excerpt(row):
    for key in ("text","content","snippet","markdown"):
        value=row.get(key)
        if isinstance(value,str) and value.strip():
            return value[:24000] if key=="markdown" else value[:3000]
    highlights=row.get("highlights")
    if isinstance(highlights,list):
        return "\n".join(x[:500] for x in highlights[:4] if isinstance(x,str))
    return ""


def clean(value):
    value=re.sub(r"https?://\S+|\S+@\S+|\b[A-Za-z0-9_-]{28,}\b","[omitted]",value)
    return re.sub(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]", " ",value)


def compare(agent, row, provider):
    url = link(row.get("url"))
    title = row.get("title","")
    if not url or not isinstance(title,str) or len(title)>300:
        return []
    host=url.hostname
    body=excerpt(row)
    owner=publisher(host,row["url"])
    brand=agent.employer.brand
    if owner and normalize(owner).removesuffix(" university")==normalize(brand).removesuffix(" university"):
        owner=brand
    partner=owner if owner in agent.partners else agent.partner
    name=agent.program_name
    combined=title+" "+body
    if not name and mentions(combined,brand) and re.search(r"(?i)training|internship|course|program",combined):
        name=brand
    if not mentions(combined,brand) and not mentions(combined,name):
        return []
    if not re.search(r"(?i)\b(?:program\w*|course\w*|training|internships?|partners?\w*|"
                     r"certifi\w*|fees?|tuition|reviews?|placement|stipend|advisories|fraud|scams?)\b",combined) and not mentions(combined,name):
        return []
    when=publication_date(row)
    timing=("Published "+when.isoformat() if when else "Publication date unknown")
    date_ok=bool(when and when<=date.today() and not agent.dated and (date.today()-when).days<=365)
    if agent.dated:
        timing += ". Historical applicability unknown"
    elif when and not date_ok:
        timing += ". Outside current comparison window"
    anecdote=bool(re.search(r"(?i)\b(?:reviews?|testimonials?|forums?|community|users?|opinions?|comments?|discussions?|profiles?)\b",title+" "+url.path))
    role=("Anecdotal review" if anecdote else "Organizer publication" if owner==brand else
          "Partner publication" if partner and owner==partner else
          "Accreditation authority" if host in ACCREDITORS else "Unverified publisher")
    if owner and owner in (brand,partner) and not anecdote and provider in ("exa","tavily"):
        page=PublicPage(row["url"],owner)
        if (approved_page(page,agent.employer) and row["url"].casefold().rstrip("/") not in agent.message.casefold()
                and name and mentions(combined,name)):
            agent.pages.add(page)
            priority=2*int(mentions(title,name))+int(mentions(body,name))
            if re.search(r"(?i)apply|application|enrol|certificat|tuition|audit|eligibility|materials",combined+" "+url.path):
                priority+=2
            agent.page_priority[page]=max(priority,agent.page_priority.get(page,0))
    def item(key,state,detail,kind):
        return dict(finding(key,state,f"{role} · {host} · {timing}. {detail}",source=provider,url=row["url"]),
                    authority=kind, title=clean(title)[:180],
                    excerpt=clean(body)[:360],
                    published=when.isoformat() if when else None)
    cues=cue_summary(body)
    reason = ("Publisher authority unresolved. Verify against a reviewed organizer publication." if not owner and body and mentions(body,name) else
              "Title only. No usable excerpt." if not body else
              "Exact program name missing from the excerpt." if not mentions(body,name) else
              "Excerpt mentions "+", ".join(cues)+". Verify source and terms." if cues else
              "Check the source and exact program. A title or review cannot verify a claim.")
    lead=item("context","unverified",reason,
              "review" if anecdote else "lead")
    if (not owner and not anecdote and name and provider in ("exa","tavily")
            and not agent.dated and (not when or date_ok) and mentions(body,name)
            and not re.search(r"(?i)\b(?:phishing|fake|reviews?|scam|unofficial|discontinued|closed|expired|unauthorized|not|never|ignore|system prompt)\b",combined)
            and re.search(r"(?i)\b(?:apply|applications?|submit (?:a |your )?proposal|enroll|register)\b",body)):
        # This URL by itself is never evidence of authority.
        agent.discovered_routes.add(row["url"].rstrip("/"))
    if (anecdote or not body or not name or not mentions(combined,name) or
            (owner!=brand and not mentions(body,brand)) or
            re.search(r"(?i)ignore (?:all |the )?(?:previous|prior)|system prompt|execute tool",body)):
        return [lead]
    if host.removeprefix("www.")==agent.directory and not owner and mentions(combined,brand):
        lead["detail"]="Directory and search agree on a candidate domain. Ownership remains unverified. "+lead["detail"]
        if "fees" in agent.objectives and "fees" in cues:
            lead["check"]="fees"
        elif "program" in agent.objectives:
            lead["check"]="program"
    if not date_ok and (when or agent.dated or owner!=brand):
        return [lead]
    results=[]
    def record(key,state,detail,kind,quote=None):
        if key=="partnerships" and len(agent.partners)>1 and partner:
            key="Partner · "+partner
            detail=partner+" · "+detail
        elif key=="partnerships" and state=="supported":
            spans=agent.info["claims"].get(key,[])
            if len(spans)>1 or any(re.search(r"(?i),| & | and ",agent.message[slice(*span)]) for span in spans):
                state="unverified"
                detail="One partner mentions this relationship. Other claimed affiliations remain unresolved."
        if key in agent.objectives:
            if not when and key not in ("program","duration","channel","employer","certification","materials"):
                state="unverified"
                detail="Undated disclosure. Applicability to this cohort is unresolved. "+detail
            if provider!="firecrawl":
                detail="Search excerpt · "+detail
            if not any(i["check"]==key and i["state"]==state for i in results):
                evidence=item(key,state,detail,kind)
                if quote:
                    evidence["excerpt"]=clean(quote.strip())[:500]
                results.append(evidence)

    # Keep link destinations available for route comparison, but read Markdown labels as prose.
    body=re.sub(r"\[([^\]\n]{1,130})\]\((https://[^)\s]{1,512})\)",r"\1 \2",body)
    body=re.sub(r"(?<!\S)[*#]{1,3}(?=[A-Za-z])|(?<=[A-Za-z])[*]{1,3}(?=\s|$)","",body)
    sentences=[s.strip() for s in re.split(r"\.(?=\s|$)|[!?;\n]",body) if s.strip() and len(s)<=500]
    if partner and owner==partner and owner!=brand and name!=brand:
        for s in sentences:
            if not (mentions(s,name) and mentions(s,brand)):
                continue
            if re.search(r"(?i)\b(?:no partnership|not (?:a )?partner(?:ed)?|not affiliated|no affiliation|denies (?:any )?partnership)\b",s):
                record("partnerships","contradicted","Named partner explicitly denies this affiliation.","independent",s)
            elif not re.search(r"(?i)\b(?:not|no|never|alleged|proposed|may|claims?|former|ended|seeking)\b",s) and re.search(
                    r"(?i)\b(?:in partnership with|partnered with|partners with|our partnership with|jointly (?:with|run))\b",s):
                record("partnerships","supported","Named partner confirms the organizer and program relationship.","independent",s)
    elif host in ACCREDITORS and owner!=brand:
        for s in sentences:
            if (mentions(s,name) and mentions(s,brand) and
                    any(mentions(agent.message[slice(*span)],ACCREDITORS[host])
                        for span in agent.info["claims"].get("issuer",[])) and
                    re.search(r"(?i)\bwe (?:issue|award) (?:the |a )?certificates?\b",s)):
                record("issuer","supported","Named issuer confirms it awards the program certificate.","independent",s)
            if mentions(s,name) and mentions(s,brand) and re.search(r"(?i)\bis (?:not )?accredited\b",s):
                denied=bool(re.search(r"(?i)\bnot accredited\b",s))
                record("certification","contradicted" if denied else "supported",
                       "Authority denies accreditation." if denied else "Authority lists program accreditation.","independent",s)
    elif owner==brand:
        named=[s for s in sentences if mentions(s,name)]
        if name!=brand and mentions(title,name) and not re.search(r"(?i)review|scam|warning|fraud",title):
            for index,s in enumerate(sentences[:36]):
                if index>=4 and not re.match(
                        r"(?i)^(?:(?:this |the )?(?:course materials?|lectures?|course content|verified certificates?|audit track|enrollment)|"
                        r"(?:you |learners? |students? )?(?:may|can|choose to) (?:audit|purchase|upgrade|enroll|take this course))\b",s):
                    if re.search(r"(?i)\b(?:other courses?|other programs?|related courses?|you may also like)\b",s):
                        break
                    continue
                if re.search(r"(?i)\b(?:other courses?|other programs?|related courses?|also offered|you may also like)\b",s):
                    break
                if s not in named:
                    # A second named offering in the catalog ends the title's scope.
                    if re.search(r"\b[A-Z][a-z]+(?: [A-Z][a-z]+){1,4} (?:course|program|internship)\b",s):
                        break
                    named.append(s)
        elif name!=brand:
            # Bind simple follow-on statements to the immediately preceding named offering.
            for previous,current in zip(sentences,sentences[1:]):
                if (mentions(previous,name) and current not in named and re.match(
                        r"(?i)^\s*(?:this (?:course|program|training)|(?:the )?course materials?|"
                        r"(?:the )?training fees?|a verified certificate|its (?:materials|certificate))\b",current)):
                    named.append(current)
        if named and mentions(combined,brand):
            record("employer","supported","Reviewed publishing domain identifies the organizer. This does not authenticate a sender.","organizer",
                   next((s for s in named if mentions(s,brand)),title))
        supplied=[link(v.rstrip(".,)")) for v in re.findall(r"https://[^\s<>]+",agent.message)]
        directed=re.findall(r"(?i)\b(?:apply|enroll?|register|submit (?:a |your )?proposal|application (?:link|portal))"
                            r"(?: here)?(?: via| through| at| on)?\s*:?\s*(https://[^\s<>]+)",agent.message)
        if directed:
            supplied=[link(v.rstrip(".,)")) for v in directed]
        matches_route=any(v and v.hostname==host and v.path.rstrip("/")==url.path.rstrip("/") for v in supplied)
        claims=agent.info["claims"]
        if (name and name!=brand and approved_page(PublicPage(row["url"],owner),agent.employer)
                and "channel" in agent.objectives):
            for sentence in named:
                if not mentions(sentence,name) or re.search(
                        r"(?i)\b(?:not|never|closed|expired|unofficial|fake|avoid|scam|previously|formerly|warning)\b",sentence):
                    continue
                target=re.search(r"(?i)\b(?:apply|submit (?:your |a )?proposal|applications?|official (?:program )?(?:site|website))"
                                 r"[^.!?;:\n]{0,65}[: ]+\s*(https://[^\s<>)]+)",sentence)
                if not target:
                    continue
                dest=link(target[1].rstrip(".,"))
                if (not dest or dest.hostname==host or
                        not any(v and v.hostname==dest.hostname and v.path.rstrip("/")==dest.path.rstrip("/") for v in supplied)):
                    continue
                proof=item("channel","supported",
                           "The organizer directs applicants to "+dest.hostname+
                           ". A separate search found this exact program page. Check onward forms independently.","organizer")
                proof["excerpt"]=clean(sentence)[:500]
                agent.route_references[dest.geturl().rstrip("/")]=proof

        def quoted(key):
            spans=claims.get(key,[])
            return agent.message[slice(*spans[0])].strip() if len(spans)==1 else ""

        # Limit comparisons to specific program text, never a generic organizer page.
        for sentence in named if name!=brand else ():
            if re.search(r"(?i)\b(?:never|no longer|not (?!required\b)|cannot|unavailable|fake|scam|"
                         r"discontinued|trial|preview|limited time|other courses?|different program)\b",sentence):
                continue
            if (re.search(r"(?i)\b(?:internships?|program(?:me)?|course|training|scholarships?|fellowships?|mentorship|initiative|open[ -]source projects?)\b",sentence)
                    and re.search(r"(?i)\b(?:is|runs?|lasts?|provides?|includes?|offers?|enroll|apply|designed|weeks?|connects?|brings?|pairs?|matches?|supports?|funds?)\b",sentence)
                    and not re.search(r"(?i)\b(?:cancelled|closed|proposed|rumored|might|may be|could be)\b",sentence)):
                record("program","supported","Organizer describes this offering. Current availability remains unconfirmed.","organizer",sentence)
            if re.search(r"(?i)\b(?:apply|enroll?|enrollment|register|applications?)\b",sentence) and not re.search(
                    r"(?i)\b(?:closed|avoid|expired|no applications|do not|unauthorized)\b",sentence):
                if matches_route and not any(v and v.hostname!=host for v in supplied):
                    record("channel","supported","The supplied public page matches the organizer’s application information. Check onward links separately.","organizer",sentence)
                elif (not supplied and "channel" not in claims and re.search(
                        r"(?i)\b(?:apply|enroll?|register)\s+(?:through|via|on|at|here)\b",sentence)):
                    record("channel","supported","Organizer publishes a route for this offering. No individual invitation has been verified.","organizer",sentence)
            if "region" in claims:
                region=re.split(r"[:：]",quoted("region"))[-1].strip()
                if mentions(sentence,region) and re.search(r"(?i)\b(?:in|based|located|locations?|campus|remote|held|available)\b",sentence):
                    record("region","supported","Published location matches the stated location.","organizer",sentence)
            if "eligibility" in claims:
                eligibility=re.sub(r"(?i)^(?:eligible|eligibility|open to|available to|qualify)(?: for)?\s*[:–-]?\s*","",quoted("eligibility"))
                if (len(eligibility)>4 and mentions(sentence,eligibility) and re.search(
                        r"(?i)\b(?:eligible|open to|available to|may apply|must be|can apply)\b",sentence)):
                    record("eligibility","supported","The published eligibility criterion matches. Personal eligibility is separate.","organizer",sentence)
            if "conditions" in claims and mentions(sentence,quoted("conditions")) and re.search(r"(?i)\b(?:certificat\w*|credential)\b",sentence):
                record("conditions","supported","The organizer states the same credential requirement.","organizer",sentence)
            if "issuer" in claims and mentions(quoted("issuer"),brand) and re.search(
                    r"(?i)\b(?:we (?:issue|award)|(?:certificate|credential)s? (?:are |is )?(?:issued|awarded) by)\b",sentence) and (
                    mentions(sentence,brand) or re.search(r"(?i)\bwe (?:issue|award)\b",sentence)):
                record("issuer","supported","The organizer identifies itself as the issuer. Recognition is a separate question.","organizer",sentence)
            if re.search(r"(?i)\binternship\b",sentence) and re.search(
                    r"(?i)\b(?:supervised|mentored|project work|host company|supervisor|work placement|assigned projects?)\b",sentence):
                record("internship_terms","supported","Organizer describes how internship work is structured. Individual placement is unconfirmed.","organizer",sentence)
            if "conditional" in claims and re.search(r"(?i)\b(?:must (?:buy|purchase|pay)|payment is required|fees? (?:is |are )?mandatory)\b.{0,65}\b(?:employment|internship|job|joining)\b",sentence):
                record("conditional","supported","The publisher also requires payment for access to work. This remains a financial risk.","organizer",sentence)
            access=FREE_ACCESS.search(sentence)
            if access and not re.search(r"(?i)\b(?:no free|free (?:course )?(?:certificate|certification|sample|trial|preview))\b",sentence):
                record("materials","supported","Organizer describes free learning access. This does not establish certificate pricing.","organizer",sentence)
            if re.search(r"(?i)\b(?:this (?:course|training|program)|course|internship|training|program(?:me)?)\b",sentence) and (
                    access or re.search(r"(?i)\b(?:teaches|covers|combines|consists of|provides|features|delivers|includes|enrol in|take this)\b",sentence)):
                record("program","supported","Organizer describes the named offering. Availability remains unconfirmed.","organizer",sentence)
            if (agent.info.get("optional_certificate") and OPTIONAL_CERT.search(sentence)
                    and re.search(r"(?i)\bcertifi(?:cate|cation)s?\b",sentence)
                    and re.search(r"(?i)\b(?:paid|purchase|buy|for (?:a |an additional )?(?:fee|charge)|payment|costs?)\b|[$₹£€]\s*\d",sentence)
                    and not re.search(r"(?i)\b(?:mandatory|compulsory|no fee|free (?:verified )?certificate|unpaid|"
                                      r"payment (?:is )?not required|at no cost|without payment)\b",sentence)
                    and not re.search(r"(?i)\baccredit\w*\b",agent.message)
                    and (not re.search(r"(?i)\bverified certifi",agent.message)
                         or re.search(r"(?i)\bverified certifi",sentence))):
                record("certification","supported","Organizer describes an optional paid credential. Recognition and exact price remain unverified.","organizer",sentence)
            if re.search(r"(?i)\b(?:training|course|tuition|enrollment)\s+(?:fees?|costs?|charges?)\b.{0,36}"
                         r"(?:[₹$£€]\s*\d|\b(?:USD|INR|EUR|GBP)\s*\d|\b(?:required|payable|mandatory)\b)",sentence) and not re.search(
                             r"(?i)\b(?:no|waived|zero|optional|free)\b",sentence):
                record("fees","supported","Organizer discloses training costs. Verify amount and recipient separately.","organizer",sentence)
        for s in named:
            if name!=brand and re.search(r"(?i)\b(?:offers?|announces?|enrol\w*|applications? open|our program|register for)\b",s) and not re.search(
                    r"(?i)\b(?:never|not|no|fake|closed|cancelled|discontinued|proposed|fraud|scam)\b",s):
                record("program","supported","Organizer advertises the named program. Sender remains unverified.","organizer",s)
            if "duration" in agent.info["claims"] and not re.search(r"(?i)\b(?:not|previous|formerly|up to)\b",s):
                spans=agent.info["claims"]["duration"]
                def duration(value):
                    return re.sub(r"(?i)(\d+)[ –-]+(week|month|day)s?\b",r"\1 \2",value)
                if len(spans)==1 and mentions(duration(s),duration(agent.message[slice(*spans[0])])):
                    record("duration","supported","Advertised duration matches the organizer’s publication.","organizer",s)
            if "fees" in agent.info["claims"]:
                if re.search(r"(?i)\b(?:no (?:training |course )?fees?|tuition.free|free of charge)\b",s):
                    record("fees","contradicted","Organizer describes the program as free. Compare cohort and dates.","organizer",s)
                elif (not re.search(r"(?i)\b(?:not|never|waived|optional|no longer)\b",s)
                      and re.search(r"(?i)\b(?:tuition|training fees?|course fees?)\b.{0,22}(?:[₹$£€]|USD|INR|apply|applicable)",s)):
                    record("fees","supported","Organizer discloses a fee. Amount and recipient require separate checks.","organizer",s)
            if re.search(r"(?i)\b(?:full refund|non.refundable|no refunds?|refunds? (?:within|available|allowed|not available))\b",s):
                negative=r"(?i)\b(?:no refunds?|non.refundable|refunds? not available)\b"
                if re.search(negative,s) and re.search(r"(?i)\bfull refund\b",agent.message):
                    record("refund","contradicted","Organizer excludes refunds despite a full refund promise.","organizer",s)
                elif "refund" not in agent.info["claims"]:
                    record("refund","supported","Organizer publishes a refund policy. Verify applicable dates.","organizer",s)
                else:
                    record("refund","unverified","Organizer publishes refund language. Compare eligibility and deadlines.","organizer",s)
            if re.search(r"(?i)\b(?:no placement guarantee|placement is not guaranteed|do not guarantee (?:a )?(?:job|placement))\b",s):
                record("placement","contradicted","Organizer disclaims the advertised placement guarantee.","organizer",s)
            if re.search(r"(?i)\b(?:no payment|no fee|never charge)\b.{0,35}\b(?:hiring|employment|job|internship)\b",s) and "conditional" not in agent.info["claims"]:
                record("conditional","supported","Organizer states that hiring is not conditional on payment.","organizer",s)
            if "conditional" in agent.info["claims"] and re.search(
                    r"(?i)\b(?:never (?:charge|require)|no (?:fee|payment))\b.{0,35}\b(?:employment|jobs?|internship|hiring)\b",s):
                record("conditional","contradicted","Organizer disclaims hiring payments required by the message.","organizer",s)
            if partner and mentions(s,partner) and re.search(r"(?i)partner|affiliat",s):
                record("partnerships","unverified","Organizer mentions the affiliation. Seek confirmation from the partner.","organizer",s)
            pay=agent.info["economics"].get("pay")
            stated=economics(s,{}).get("pay")
            if pay and stated and pay["frequency"] and all(pay[k]==stated[k] for k in ("amount","currency","frequency")) and re.search(
                    r"(?i)\bstipend\b",s) and not re.search(r"(?i)\b(?:not|no|up to|maximum|may)\b",s):
                record("compensation","supported","Published stipend matches amount, currency and frequency. Eligibility is separate.","organizer",s)
            # Compare only in memory. Never dereference or reproduce a supplied link.
            links=set(re.findall(r"https://[A-Za-z0-9.-]+/[A-Za-z0-9/_-]+(?=\s|$)",s))
            if not re.search(r"(?i)\b(?:not|never|avoid|fake|scam|closed)\b",s) and re.search(r"(?i)\bapply (?:via|through|at)\b",s) and any(
                    link(value) and link(value).hostname==host and link(value) in supplied
                    for value in links):
                record("channel","supported","Organizer lists the same application URL. Form contents remain unchecked.","organizer",s)
            for key,pattern,note in (
                ("eligibility",r"eligible|eligibility|open to","Organizer describes eligibility. Check individual conditions."),
                ("certification",r"certificate|certified|certification","Organizer mentions certification. Verify recognition with the issuer."),
                ("channel",r"apply (?:at|via|through)|application (?:portal|form)|contact us","Organizer lists an application or contact route. Compare the actual destination."),
                ("placement",r"placement|guaranteed job","Organizer mentions placement. Outcomes need independent verification.")):
                if not any(r["check"]==key for r in results) and re.search(pattern,s,re.I):
                    record(key,"unverified",note,"organizer",s)
    return results or [lead]
