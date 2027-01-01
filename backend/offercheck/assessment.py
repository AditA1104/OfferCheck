"""Local analysis. Only confirmed public terms may cross the provider boundary."""
import difflib
import re
import unicodedata
from dataclasses import dataclass

from .context import occupation
from .risk_context import context_spans, requested_documents
from .opportunity import WORK, profile, topics, REVIEWS, PARTNER, CERT, STIPEND, PLACEMENT, COST


@dataclass(frozen=True)
class Employer:
    brand: str
    legal: str
    domain: str
    careers: tuple[str, ...]


EMPLOYERS = (
    Employer("Microsoft", "Microsoft Corporation", "microsoft.com",
             ("apply.careers.microsoft.com", "careers.microsoft.com")),
    Employer("Google", "Google LLC", "google.com", ("www.google.com", "careers.google.com")),
    Employer("Apple", "Apple Inc.", "apple.com", ("jobs.apple.com",)),
    Employer("Amazon", "Amazon.com, Inc.", "amazon.com", ("amazon.jobs", "www.amazon.jobs")),
    Employer("Adobe", "Adobe Inc.", "adobe.com", ("careers.adobe.com",)),
)
ROLES = ("Software Engineer", "Data Analyst", "Data Scientist", "Product Manager",
         "Security Engineer", "Research Intern", "Business Analyst", "UX Designer",
         "Software Developer", "Program Manager", "Machine Learning Engineer")


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def lookup(company, title):
    employer = next((e for e in EMPLOYERS if normalize(company) in
                     (normalize(e.brand), normalize(e.legal))), None)
    role = next((r for r in ROLES if normalize(title) == normalize(r)), None)
    return employer, role


def domain_ascii(domain):
    domain = domain.lower().encode("idna").decode("ascii")
    labels = domain.split(".")
    if (len(domain) > 253 or len(labels) < 2 or labels[-1].isdigit() or
            not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x)
                    for x in labels)):
        raise ValueError("Invalid domain")
    return domain


def finding(check, state, detail, points=0, source="local", url=None):
    return dict(check=check, state=state, detail=detail, points=points,
                source=source, url=url)


def sender_check(domain, employer):
    if domain in {"gmail.com", "googlemail.com", "yahoo.com", "hotmail.com", "outlook.com",
                  "icloud.com", "proton.me", "protonmail.com", "live.com", "yahoo.co.in"}:
        return dict(finding("sender", "suspicious", "Personal mailbox provider. Confirm the recruiter’s "
                       "affiliation separately. This alone does not prove fraud.", 10), rule="personal_mail", basis="Reviewed sender domain")
    if not domain or not employer:
        return finding("sender", "unverified", "No sender or reviewed employer domain.")
    if domain == employer.domain or domain.endswith("." + employer.domain):
        return finding("sender", "supported", "Domain matches the local employer directory. "
                       "Sender control and email authenticity remain unverified.")
    brand = employer.brand.lower()
    mapping = str.maketrans("01аеросі", "olaepoci")
    labels = domain.encode("ascii").decode("idna").lower().translate(mapping).split(".")
    similar = any(brand in x.split("-") or difflib.SequenceMatcher(None, brand, x).ratio() >= .86
                  or re.fullmatch(re.escape(brand) + r"(?:jobs|careers|hiring|recruitment|hr)", x)
                  for x in labels)
    if not similar and any(label.startswith("xn--") for label in domain.split(".")):
        return finding("sender", "unverified", "Internationalized sender domain. Check its spelling independently.")
    if similar:
        return dict(finding("sender", "suspicious", "Brand-like sender outside the reviewed domain.", 30),
                    rule="lookalike", basis="Reviewed sender compared with employer directory")
    return finding("sender", "unverified", "Different sender domain. Check agency affiliation.")


FEE_NOUN = (r"(?:(?:fully |partially )?refundable |one[ -]time |advance |upfront |"
            r"recruitment |processing |application |security |verification |onboarding |"
            r"registration |administrative |reservation |joining |documentation ){0,4}"
            r"(?:fees?|charges?|deposit|payment)\b")
OBLIGATION = r"(?:mandatory|compulsory|required|necessary|payable|due|to be paid|must be (?:paid|made|received|submitted|settled|cleared))"
SENSITIVE = (r"(?:identity|identification|government[ -]issued (?:id|identification)|photo id|"
             r"bank(?:ing)?(?: account)?|financial|passport|national id|government id)"
             r"(?: (?:and|&|or) (?:identity|bank(?:ing)?(?: account)?|financial))?"
             r" (?:proof|documents?|verification|details|credentials|information|numbers?|records?|copies|particulars)\b")

RULES = (
    (40, "Upfront fee request", r"\b"+OBLIGATION+r"\s+(?:(?:to (?:make|submit|cover)|an?|the|your)\s+){0,3}"+FEE_NOUN+
     r"|\b"+FEE_NOUN+r"(?: (?:of|for|amounting to))?[: ]*(?:(?:INR|USD|EUR|GBP|Rs|[₹$£€])\s*[\d,.]+)?"
     r"\s*(?:(?:is|are|will be|remains|must be)\s+)?"+OBLIGATION+r"\b|"
     r"\b(?:fully )?refundable (?:recruitment|onboarding|joining|verification|processing|security) "
     r"(?:fee|charge|deposit)\s*(?:of|:|amounting to)\s*(?:[₹$£€]|INR|USD|GBP|EUR)\s*[\d,]+|"
     r"\b(?:make|arrange|complete|settle|cover|clear|process)\s+(?:(?:a|an|the|your)\s+)?"+FEE_NOUN+
     r"|\b(?:pay|send|transfer|deposit|submit|remit|wire)\b(?!\s+(?:is|rate|range|starts|of)\b).{0,45}?"
     r"(?:\b(?:fees?|deposit|payment|money|inr|rs)\b|[₹$]\s*\d)|"
     r"\b(?:registration|training|processing|equipment|recruitment|joining|application) fees? (?:are |is )?(?:required|mandatory)|"
     r"\b(?:mandatory|required|compulsory|non.refundable) (?:recruitment |joining |processing |application |security )?"
     r"(?:fees?|deposit|payment)\b|"
     r"\bpay (?:us |first )?(?:to |before (?:you )?)(?:secure|accept|obtain|receive|start|begin|get|confirm) "
     r"(?:(?:a|an|the|this|your) )?(?:job|work|hired|position|employment|offer|internship|interview)\b|"
     r"\b(?:must|need to|have to|required to) pay\b.{0,45}\b(?:job|work|hired|employment|offer|internship|interview)\b|"
     r"\b(?:fees?|payment|deposit|tuition)\b.{0,25}?\b(?:required|mandatory|needed|must be paid|to secure|to obtain|to receive|before)\b"
     r".{0,35}?\b(?:job|work|hired|offer|internship|employment|joining|interview)\b"),
    (40, "Sensitive document or banking request",
     r"\b(?:submit|share|furnish|provide|complete|undergo|upload|forward|verify|supply|send|confirm|attach|disclose|collect|request|require)\b"
     r".{0,55}?\b"+SENSITIVE+
     r"|\b"+SENSITIVE+r".{0,35}?\b(?:required|mandatory|requested|needed|must be (?:completed|provided|submitted)|before (?:your |the )?(?:offer|interview|selection))\b|"
     r"\b(?:send|share|provide|upload|submit|email|text|reply with)\b.{0,48}?"
     r"\b(?:bank (?:account|details)|routing number|passport (?:copy|number|scan)|"
     r"(?:copy|scan|photo) of (?:your )?(?:id|passport)|aadhaar|ssn|social security number|card number)\b"),
    (45, "Credential request", r"\b(?:send|share|provide|submit|enter)\b.{0,36}"
     r"\b(?:otp|password|one.time (?:code|password)|pin|verification code|login code)\b"),
    (15, "Selection without assessment", r"\b(?:guaranteed (?:selection|job)|no (?:previous |prior )?(?:experience (?:or |and )?(?:a )?)?(?:(?:additional|further|formal|technical|in.person|prior|final) ){0,3}interviews? (?:(?:is|are|will be) )?(?:required|needed|necessary)|"
     r"(?:selected|hired|appointed) without (?:an? )?(?:formal |technical )?(?:interview|assessment)|"
     r"(?:technical |formal )?interviews? (?:have been |has been |are |is )?(?:waived|skipped)|"
     r"(?:technical |formal )?interviews? (?:is |are |will be )?not (?:required|necessary|needed))\b"),
    (10, "Pressure to act quickly", r"\b(?:act now|immediately|(?:respond|pay|confirm|reply|act) (?:urgently|right away|by (?:today|tonight|end of day))|(?:offer|link) expires (?:today|in \d+ hours?)|within (?:the next )?\d+ (?:minutes|hours)|\d+[ -]hour (?:payment |response )?deadline)\b"),
    (10, "Vague role or duties", r"\b(?:(?:easy|simple|flexible|online|remote|"
     r"work from home)\s+){1,3}(?:opportunity|tasks?|jobs?|work|position)\b|"
     r"\b(?:duties|responsibilities|tasks) (?:will be )?(?:explained later|disclosed after payment|unspecified)\b|"
     r"\b(?:role|position|job title)\s*:\s*(?:unspecified|various roles|multiple positions)\b"),
    (20, "Unusually attractive promise", r"\b(?:guaranteed (?:income|earnings|profits?)|"
     r"(?:high|excellent|huge) (?:pay|income|salary|earnings) (?:for|with) (?:little|minimal|no|easy)|"
     r"(?:earn|make|get paid)\b.{0,20}(?:[₹$£€]|rs\b|inr|usd)\s*[\d,]+.{0,42}"
     r"(?:daily|per day|a day|an hour|per hour|minutes|no experience|no effort|hours? a day))"),
    (15, "Request to move off official channels", r"\b(?:message|dm|add|contact|ping|join|"
     r"switch|move|continue|connect|chat|reply|text|reach|apply|interview|send)\b.{0,45}"
     r"\b(?:whats\s?app|telegram|signal|wechat|personal (?:e-?mail|number|account)|private (?:chat|email|account)|non-school email)\b|"
     r"\b(?:whats\s?app|telegram) (?:me|us|only)\b"),
)


def unusual(quote):
    """Avoid treating ordinary pay rates as suspicious merely for stating an amount."""
    if re.search(r"guaranteed|no (?:effort|experience)|little|minimal", quote, re.I):
        return True
    amount = re.search(r"([₹$£€]|rs|inr|usd)\s*([0-9][0-9,]{0,14})", quote, re.I)
    if not amount:
        return False
    hourly = "hour" in quote.lower()
    rupees = amount[1].lower() in ("₹", "rs", "inr")
    threshold = (5000 if hourly else 10000) if rupees else (200 if hourly else 1000)
    value = int(amount[2].replace(",", ""))
    duration = re.search(r"\b([1-9][0-9]?)\s*(minutes|hours? a day)", quote[amount.end():], re.I)
    if duration:
        hours = int(duration[1]) / (60 if duration[2].lower() == "minutes" else 1)
        return value / hours >= (5000 if rupees else 200)
    return value >= threshold


def highlights(text):
    """Offsets into the original message, shared by scoring and highlighting."""
    spans = []
    for sentence in re.finditer(r"(?:[^.!?;\n]|\.(?=\d))+", text):
        for points, label, pattern in RULES:
            for match in re.finditer(pattern, sentence.group(), re.I):
                before = re.split(r"\b(?:but|however|instead)\b", sentence.group()[max(0,match.start()-100):match.start()], flags=re.I)[-1]
                quote = match[0]
                if re.search(r"\b(?:never|not|no need to|don['’]t|avoid|beware of|scammers (?:may|will|often)|report requests to|won['’]t)\b[^.,]*$",
                             before, re.I):
                    continue
                if label!="Selection without assessment" and re.search(r"\b(?:no fees?|without payment|not required|never|do not)\b", quote, re.I):
                    continue
                if label in ("Upfront fee request","Sensitive document or banking request"):
                    if re.search(r"(?i)\b(?:not|never|won['’]t|without|optional|waived|no longer)\b",quote):
                        continue
                    if re.search(r"(?i)\b(?:no|without|avoid|waive|waived|optional|exempt from|do not require)\s+(?:(?:a|any|the|such)\s+)?$",before):
                        continue
                    if re.match(r"(?i)\s+(?:(?:is|are|will be)\s+)?(?:not (?:needed|required)|optional|waived|unnecessary)\b",sentence.group()[match.end():]):
                        continue
                if label == "Sensitive document or banking request":
                    # A post-hire instruction for a controlled payroll portal differs from an email request.
                    clause=sentence.group()
                    if (re.search(r"(?i)\b(?:payroll|direct deposit|onboarding)\b",clause)
                            and re.search(r"(?i)\b(?:after (?:you (?:join|start)|joining|hire|hiring|acceptance)|"
                                          r"(?:secure|official|employee|internal|payroll|onboarding) (?:portal|system|platform))\b",clause)
                            and not re.search(r"(?i)\b(?:before|email|reply|whatsapp|telegram|urgent|immediately|fee)\b",clause)):
                        continue
                if label=="Selection without assessment" and re.search(r"(?i)\b(?:additional|further)\b",quote):
                    if re.search(r"(?i)\b(?:completed|passed|attended|following|after) (?:your |the |a )?(?:first |technical |final )?interview\b",text):
                        continue
                if label == "Upfront fee request" and re.search(
                        r"\b(?:we (?:will )?|employer )$|\b(?:salary|hourly|annual|base) $", before, re.I):
                    continue
                if label == "Upfront fee request":
                    clause = sentence.group()
                    if re.search(r"(?i)\b(?:paid|covered|borne|settled) by (?:us|the (?:company|employer))\b|"
                                 r"\b(?:is|are|will be) (?:waived|not (?:required|necessary|payable|mandatory))\b",
                                 clause[match.start():match.end()+48]):
                        continue
                    # A payment-related code or direct-deposit form is not a transfer.
                    if re.search(r"(?i)\b(?:direct deposit|bank details|otp|password|verification code|"
                                 r"receipt|proof of|confirmation of|details of|invoice)\b", quote) or re.match(
                            r"(?i)\s+(?:receipt|proof|details|confirmation|code|verification|history|information)\b",
                            clause[match.end():]):
                        continue
                    if re.search(r"(?i)\b(?:no|without|avoid|never|not) (?:a |any )?$", before) or re.match(
                            r"(?i)\s+(?:is |are )?(?:waived|optional|not required)\b", clause[match.end():]):
                        continue
                    if re.search(r"(?i)\b(?:training|course|tuition|bootcamp|certification|certificate|workshop|enrollment|classes)\b",
                                 clause) and not re.search(
                            r"(?i)\b(?:equipment|processing|joining|hiring|recruitment|interview|employment|"
                            r"job offer|start work|get hired|secure (?:your |the |a )?(?:job|position|internship))\b|"
                            r"\b(?:for|before|obtain|receive|start|get|begin|accept|confirm) (?:your |the |an? )?"
                            r"(?:job|internship|offer|position|work)\b",
                            before + re.split(r"(?i)\b(?:no|without|does not|not a)\b", clause[match.start():])[0]):
                        continue
                if label == "Vague role or duties" and re.fullmatch(
                        r"(?i)(?:(?:remote|online|flexible|work from home) )+(?:opportunity|position|job|work)", quote):
                    continue
                if label == "Unusually attractive promise" and (
                        not unusual(quote) or not re.search(r"(?i)guaranteed|little|minimal|no effort|easy",quote)
                        and not re.search(r"(?i)\b(?:simple tasks?|unspecified duties|telegram|whatsapp|personal email|randomly selected)\b",text)):
                    continue
                if label == "Pressure to act quickly" and re.search(
                        r"\b(?:start|join|available|respond to you|contact you)\s*$", before, re.I):
                    continue
                start = sentence.start() + match.start()
                spans.append(dict(start=start, end=start+len(quote), label=label, points=points))
    for a,b in requested_documents(text).values():
        if not any(s["label"]=="Sensitive document or banking request" and s["start"]<=a<s["end"] for s in spans):
            spans.append(dict(start=a,end=b,label="Sensitive document or banking request",points=WEIGHTS["identity"]))
    weights={label:points for points,label,_ in RULES}
    for start,end,label in context_spans(text):
        overlap=next((span for span in spans if span["label"]==label and
                      span["start"]<end and start<span["end"]),None)
        if overlap:
            overlap["context_span"]=[start,end]
        else:
            spans.append(dict(start=start,end=end,label=label,points=weights[label]))
    # A student audience alone carries no points. Require explicit unsolicited
    # selection plus an independent warning in the same message.
    student = re.search(r"\b(?:dear students?|university students?|college students?|student body)\b", text, re.I)
    selection = re.search(
            r"\b(?:randomly selected|no application (?:is )?required|without applying|"
            r"selected from (?:the |your )?(?:school|university|student) directory)\b", text, re.I)
    if student and spans and selection:
        spans.append(dict(start=student.start(), end=student.end(), related_span=list(selection.span()),
                          label="Unsolicited student recruitment with other warnings", points=10))
    return sorted(spans, key=lambda s:s["start"])


def indicators(message):
    seen = set()
    for span in highlights(message):
        if span["label"] in seen:
            continue
        seen.add(span["label"])
        item = finding("message", "suspicious", span["label"], span["points"], "local message")
        item["span"] = [span["start"], span["end"]]
        item["rule"] = MESSAGE_RULES[span["label"]]
        if "context_span" in span:
            item["context_span"]=span["context_span"]
        if "related_span" in span:
            item["related_span"] = span["related_span"]
        if item["rule"]=="identity":
            item["documents"]=requested_documents(message)
        if item["rule"]=="payment":
            passage=message[slice(*item.get("context_span",item["span"]))]
            match=re.search(r"(?i)\b((?:non[ ‑-]?)?refundable[ ‑-]+(?:recruitment |registration |security |processing |joining |hiring )?(?:fees?|charges?|deposit))\b",passage)
            if match:
                item["fee_type"]=match[1].capitalize()
        yield item


MESSAGE_RULES = {
    "Upfront fee request": "payment",
    "Sensitive document or banking request": "identity",
    "Credential request": "credentials",
    "Selection without assessment": "selection",
    "Pressure to act quickly": "pressure",
    "Vague role or duties": "vague",
    "Unusually attractive promise": "reward",
    "Request to move off official channels": "channel",
    "Unsolicited student recruitment with other warnings": "unsolicited",
}
WEIGHTS = {MESSAGE_RULES[label]: points for points, label, _ in RULES}
WEIGHTS.update(unsolicited=10, paid_placement=20, personal_mail=10, lookalike=30, listing_conflict=25)
RATIONALE = {
    "credentials": "A code or password can grant direct access to an account.",
    "identity": "Identity and banking records can be misused. Verify the onboarding process first.",
    "payment": "Paying a recruiter exposes the applicant to direct financial loss.",
    "lookalike": "A similar spelling outside a reviewed domain can impersonate the employer.",
    "listing_conflict": "The same job reference points to another role on the official listing.",
    "paid_placement": "A placement promise may influence a tuition payment. Check the written conditions.",
    "reward": "An outsized reward for little effort may be used to attract applicants.",
    "selection": "Skipping assessment removes a usual hiring safeguard.",
    "channel": "Moving the conversation can make independent verification harder.",
    "personal_mail": "A personal mailbox provides limited evidence of affiliation.",
    "pressure": "A short deadline limits time for verification.",
    "vague": "Unspecified duties make the offer harder to check.",
    "unsolicited": "Unrequested selection reinforces an independent warning. Student status alone adds nothing.",
}
# Highest applicable floor wins. Each pair represents two different harms.
INTERACTIONS = (
    (95, "payment", "credentials", "A payment demand accompanies a request for access credentials"),
    (90, "lookalike", "payment", "A lookalike sender requests an upfront recruitment payment"),
    (90, "lookalike", "credentials", "A lookalike sender requests access credentials"),
    (85, "lookalike", "identity", "A lookalike sender requests financial or identity information"),
    (85, "payment", "identity", "A payment demand accompanies a request for financial or identity information"),
)


def rating(points, gaps):
    score = min(100, points)
    band = ("Critical risk" if score >= 90 else "Very high risk" if score >= 70 else
            "High risk" if score >= 40 else "Caution" if score >= 20 else "Few detected warning signs")
    return score, band, "Inconclusive" if score < 20 and gaps else band


def valid_span(span, length):
    return (isinstance(span, list) and len(span) == 2 and all(type(n) is int for n in span)
            and 0 <= span[0] < span[1] <= length)


def score_items(items, length):
    scored = {}
    for index, item in enumerate(items, 1):
        rule = item.get("rule")
        if not item["points"]:
            continue
        if rule in ("lookalike", "personal_mail"):
            grounded = item["check"] == "sender" and bool(item.get("basis"))
        elif rule == "listing_conflict":
            grounded = item["check"] == "vacancy" and item["source"] == "firecrawl" and bool(item.get("basis"))
        else:
            grounded = item["check"] == "message" and valid_span(item.get("span"), length)
            if rule in ("paid_placement", "unsolicited"):
                grounded = grounded and valid_span(item.get("related_span"), length)
        if rule not in WEIGHTS or rule in scored or not grounded:
            item["points"] = 0
            continue
        item["points"] = WEIGHTS[rule]
        item["why"] = RATIONALE[rule]
        scored[rule] = item.get("id", f"E{index}")
    base = sum(WEIGHTS[key] for key in scored)
    for floor, left, right, reason in INTERACTIONS:
        if left in scored and right in scored:
            extra = max(0, floor - base)
            return base + extra, dict(floor=floor, added=extra, evidence=[scored[left], scored[right]],
                                     reason=reason)
    return base, None


def report(items, mode, conflicts=(), program=False, message_length=8000, objectives=None, course=False):
    items = [dict(item) for item in items]
    total, interaction = score_items(items, message_length)
    supported = {i["check"] for i in items if i["state"] == "supported"}
    for key in conflicts:
        supported.difference_update({"company": {"employer", "registry", "vacancy", "sender"},
                                     "domain": {"sender"}}.get(key, {"vacancy"}))
    objectives = objectives or ["registry","employer","sender","vacancy"]
    supported.difference_update(i["check"] for i in items if i["state"]=="contradicted")
    if "company" in conflicts:
        supported.intersection_update({"sender"} if not program else set())
    gaps = sorted(set(objectives) - supported)
    score, band, label = rating(total, gaps)
    actions = ["Verify independently through the employer. Do not pay or share credentials."]
    if course:
        actions=["Check enrollment on the institution’s course page. Compare free access with any optional verified certificate and its price."]
        if "fees" in objectives:
            actions.append("Confirm the published tuition and which materials it includes.")
    elif program:
        actions = ["Check the organizer’s program page for the current cohort and application route. A program description does not establish an open vacancy."]
        if "duration" in gaps:
            actions.append("Compare the dates and duration for your location.")
        if "fees" in objectives:
            actions.append("Get an itemized fee schedule and cancellation policy before enrolling.")
        if "conditional" in objectives:
            actions.append("Ask whether the internship requires buying training and who supervises the work.")
    if any(i.get("rule")=="selection" for i in items):
        actions.append("Ask who will interview you and how the employer verifies applicants.")
    flags = {i["detail"] for i in items if i["points"]}
    if "Upfront fee request" in flags:
        actions.append("Stop any transfer. If you paid, contact your bank through its official channel.")
    if "Credential request" in flags or "Sensitive document or banking request" in flags:
        actions.append("Withhold codes and identity documents. If exposed, secure the affected accounts.")
    if not course and ("Request to move off official channels" in flags or "sender" in gaps):
        actions.append("Use a published recruiting address instead of replying to the supplied contact.")
    partners = [key.split(" · ")[1] for key in gaps if key.startswith("Partner · ")]
    if partners:
        actions.append("Seek separate program announcements from "+", ".join(partners)+". Logos alone do not confirm a relationship.")
    if "partnerships" in gaps:
        actions.append("Ask the named partner to confirm this specific program and cohort.")
    if "compensation" in gaps:
        actions.append("Get the rate, expected hours and eligibility in writing.")
    if "vacancy" in gaps and not program:
        actions.append("Ask recruiting to confirm the role and job ID for the date of the offer.")
    return dict(mode=mode, objectives=objectives, risk=label, band=band, interaction=interaction, heuristic_points=score, unresolved=gaps,
                evidence=items, warning="Points are not a probability. No offer is guaranteed safe.",
                advice=" ".join(actions))


def public_term(value):
    """Narrow outbound fields, even after explicit user confirmation."""
    if not isinstance(value, str) or not 2 <= len(value) <= 80:
        return False
    value = re.sub(r"(?i)\b(inc|ltd|corp|co|pvt)\.(?= |$)", r"\1", value)
    if not re.fullmatch(r"[\w &+'’#,-]+", value) or not any(c.isalpha() for c in value):
        return False
    return not re.search(r"_|(?:\d[ -]*){4}|\b(?:https?|www|otp|password|token|"
                         r"email|phone|address|secret|account|passport|private key)\b", value, re.I)


def public_fields(company, title):
    title = occupation(title)
    employer, role = lookup(company, title)
    brand = employer.brand if employer else company.strip()
    legal = employer.legal if employer else brand
    title = role or title.strip()
    if not public_term(brand) or (title and not public_term(title)):
        raise ValueError
    return {"company": brand, "legal": legal, "title": title}


def research_terms(info, message):
    research, reviews = topics(info)
    fields = dict(research=research, reviews=reviews)
    if info["program"]:
        from .opportunity import followup_topics
        fields["followups"]=" · ".join(topic for topic,_ in followup_topics(info))
        # Only explicitly labelled public program geography, never a sender or home address.
        region = re.search(r"(?im)^program(?:me)? location:\s*([A-Za-z][A-Za-z -]{1,39})$",message)
        from .context import organization_label
        if region and public_term(region[1]) and not organization_label(region[1],"") and not lookup(region[1],"")[0]:
            fields["region"]=region[1]
        from .providers import PUBLIC_HOSTS, link
        sites = {u.hostname for value in re.findall(r"https://[^\s<>]+",message)
                 if (u:=link(value.rstrip(".,)"))) and u.hostname in PUBLIC_HOSTS}
        if sites:
            fields["sites"]=", ".join(sorted(sites)[:3])
    if info["program"] and reviews != REVIEWS and reviews in (PARTNER, CERT, STIPEND, PLACEMENT, COST):
        fields["alternative"] = REVIEWS
    if reviews == PARTNER:
        for span in info["claims"]["partnerships"]:
            quote = message[slice(*span)]
            partner = next((e for e in EMPLOYERS if re.search(
                r"(?<!\w)" + re.escape(e.brand) + r"(?!\w)", quote, re.I)), None)
            if partner:
                fields.update(partner=partner.brand, publication=partner.domain)
                break
        from .providers import PARTNER_DOMAINS
        roster = {**PARTNER_DOMAINS, **{e.brand:e.domain for e in EMPLOYERS}}
        names = [brand for brand in roster if any(re.search(r"(?i)(?<!\w)"+re.escape(brand)+r"(?!\w)",message[slice(*span)])
                  for span in info["claims"]["partnerships"])]
        if names:
            primary=fields.get("partner",names[0])
            fields.update(partner=primary,publication=roster[primary])
            if len(names)>1:
                fields["partners"]=", ".join(n for n in names if n!=primary)
    names = info["claims"].get("program", [])
    if info["program"] and len(names) == 1:
        name = message[slice(*names[0])].strip()
        if not public_term(name) and info["claims"].get("course_code"):
            name=message[slice(*info["claims"]["course_code"][0])]
        if public_term(name):
            fields["program"] = name
    return fields


def partner_candidate(info, message):
    """Only propose a single organizational name for separate public approval."""
    mentions = info["claims"].get("partnerships", [])
    if len(mentions) != 1:
        return None
    match = re.fullmatch(r"(?i:partnerships? with|partnered with|partners? with|affiliated with) "
                         r"([A-Z][A-Za-z-]+(?: [A-Z][A-Za-z-]+){0,3} "
                         r"(?:Systems|Labs|Technologies|Institute|University|College|Corporation|Foundation|Ltd))",
                         message[slice(*mentions[0])].strip())
    if match and public_term(match[1]):
        return match[1]


def research_fields(company, title, message, historical, include_partner=False, *, info=None):
    info = info or profile(message)
    if not company:
        terms=research_terms(info,message)
        subject=terms.get("program") if info["program"] else occupation(title)
        if not public_term(subject) or historical and not info["program"]:
            raise ValueError
        return dict(company="",legal="",title="" if info["program"] else subject,**terms)
    scope = info["program"] or historical or not occupation(title)
    fields = public_fields(company, "" if scope else title)
    if scope:
        fields.update(research_terms(info, message))
        if include_partner and fields["reviews"]==PARTNER and not fields.get("partner"):
            candidate = partner_candidate(info, message)
            if candidate:
                fields["partner"] = candidate
    return fields


def contextual_items(text, info, spans, upfront=False):
    """Recheck excerpts locally. Never trust a supplied label as proof."""
    claims = info["claims"]
    details = {
        "fees": "Fee language. Confirm total cost, refunds and whether payment affects hiring.",
        "channel": "Application channel stated. Confirm it through the organizer before sharing data.",
        "partnerships": "Affiliation claimed. Check the partner’s own announcements.",
        "placement": "Placement promise. Check written conditions and independent outcomes.",
        "qualifications": "Check eligibility and recognition with the issuing institution.",
        "program": "Program name stated. Confirm the syllabus and organizer independently.",
        "materials": "Free learning materials claimed. Check whether graded access costs extra.",
        "issuer": "Named certificate issuer. Verify directly with that institution.",
        "refund": "Refund terms claimed. Confirm the cancellation window.",
        "eligibility": "Eligibility conditions stated. Confirm who qualifies.",
        "conditional": "Check whether the payment is a condition of employment.",
        "deadline": "Response or payment deadline stated. Check the requested action.",
        "workload": "Hours stated. Confirm the expected schedule.",
        "affiliation": "Institutional affiliation claimed. Verify with the institution.",
        "duration": "Duration stated. Confirm the dates in written terms.",
        "compensation": "Compensation stated. Confirm who pays whom and when.",
    }
    if info["kind"]=="Standalone educational course":
        details["fees"]="Check tuition and any separate certificate price on the course page."
        details["program"]="Compare the course name and syllabus with the institution’s catalog."
    evidence = {k: (v[0], "local message") for k,v in claims.items()}
    for s in spans:
        if not s.get("advisory"):
            continue
        quote = text[s["start"]:s["end"]]
        for kind, key, pattern in [
            ("payment", "fees", r"\b(?:fees?|tuition|deposit|pay us|payment required|remit|send funds|wire funds)\b"),
            ("off_channel", "channel", r"\b(?:forms?|forms\.gle|personal chat|private inbox|external portal|messenger)\b"),
            ("promise", "placement", r"\b(?:assure|promise|guarantee)\b.{0,35}\b(?:job|employment|placement)\b")]:
            if s["kind"] == kind and re.search(pattern, quote, re.I) and not re.search(
                    r"(?i)\b(?:no|without|waived|never|not|avoid)\b", text[max(0,s["start"]-20):s["end"]+15]):
                evidence[key] = ([s["start"],s["end"]], "validated local suggestion")
    for key, (span, source) in evidence.items():
        if key not in details:
            continue
        item = finding("message", "unverified", details[key], source=source)
        item["span"] = span
        yield item
    if "fees" in evidence and "channel" in evidence:
        yield finding("message", "unverified", "Verify the application channel and fee recipient separately through published contacts.")
    if not upfront and "fees" in evidence and "placement" in evidence:
        item = finding("message", "suspicious",
                       "Fees alongside a placement promise. Verify hiring conditions before paying.", 20)
        item.update(rule="paid_placement", span=evidence["placement"][0], related_span=evidence["fees"][0])
        yield item
    elif not upfront and "fees" in evidence and info["kind"]!="Standalone educational course" and re.search(WORK, text, re.I):
        yield finding("message", "unverified", "Work and fees appear together. Establish whether tuition is optional or required for work.")
    denial = re.search(r"(?i)\b(?:no fees? (?:ever|of any kind)|we (?:never charge|do not charge) (?:any )?fees?)\b", text)
    if upfront and denial:
        item = finding("message", "contradicted", "A no-fee assurance conflicts with a payment request. Verify the terms independently.")
        item["span"] = list(denial.span())
        yield item


def contextual_risks(text, info, spans, local):
    """Require semantics and independent context even when an excerpt came from the model."""
    from .language import VAGUE, CHANNEL, UNSOLICITED, NEGATION
    seen = {i["rule"] for i in local}
    def locate(pattern):
        for m in re.finditer(pattern, text, re.I):
            before = re.split(r"[.;!?\n]",text[max(0,m.start()-65):m.start()])[-1]
            if not re.search(NEGATION, before+m[0], re.I):
                return list(m.span())
        return None

    def evidence(kind, rule, span, detail, related=None):
        matched = any(s.get("kind")==kind and s.get("advisory") and
                      s["start"] < span[1] and span[0] < s["end"] for s in spans)
        item = finding("message","suspicious",detail,WEIGHTS[rule],
                       "validated local suggestion" if matched else "local message")
        item.update(span=span,rule=rule)
        if related:
            item["related_span"]=related
        seen.add(rule)
        return item

    vague, move, unsolicited = locate(VAGUE), locate(CHANNEL), locate(UNSOLICITED)
    # A model can identify a literal, semantically validated paraphrase.
    # The combination and amount thresholds are still deterministic.
    if not vague:
        vague = next(([s["start"],s["end"]] for s in spans
                      if s.get("advisory") and s.get("kind")=="vague_role"),None)
    institutional = info["claims"].get("affiliation")
    if move and "channel" not in seen and (vague or unsolicited or institutional or "selection" in seen):
        yield evidence("off_channel","channel",move,"Request to move off official channels")
    if vague and "vague" not in seen and (unsolicited or "channel" in seen or "selection" in seen):
        yield evidence("vague_role","vague",vague,"Vague role or duties")
    if unsolicited and "unsolicited" not in seen and "channel" in seen and ({"vague","selection"} & seen):
        yield evidence("vague_role","unsolicited",unsolicited,
                       "Unrequested selection alongside outreach and screening concerns",move or vague or
                       next((i["span"] for i in local if i.get("rule")=="channel"),None))
    pay = info["economics"]
    if "hourly" in pay and "workload" in pay and "reward" not in seen and (
            ({"vague","selection"} & seen and ("channel" in seen or "unsolicited" in seen)) or
            (unsolicited and "channel" in seen)):
        currency = pay["pay"]["currency"]
        threshold = {"USD":100,"$":100,"GBP":100,"EUR":100,"INR":5000}.get(currency)
        if threshold and pay["hourly"][0] >= threshold:
            low, high = pay["hourly"]
            yield evidence("promise","reward",pay["pay"]["span"],
                           f"Implied {currency} {low:g}–{high:g} per hour alongside other outreach warnings.",
                           pay["workload"]["span"])
    if institutional and "channel" in seen:
        yield finding("message","unverified","Confirm the claimed affiliation with the institution before moving to personal email.")
