"""Local analysis. Only confirmed public terms may cross the provider boundary."""
import difflib
import re
import unicodedata
from dataclasses import dataclass

from .context import occupation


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
        return finding("sender", "suspicious", "Personal mailbox provider. Confirm the recruiter’s "
                       "affiliation separately. This alone does not prove fraud.", 10)
    if not domain or not employer:
        return finding("sender", "unverified", "No sender or reviewed employer domain.")
    if domain == employer.domain or domain.endswith("." + employer.domain):
        return finding("sender", "supported", "Domain matches the local employer directory. "
                       "Sender control and email authenticity remain unverified.")
    brand = employer.brand.lower()
    mapping = str.maketrans("01аеросі", "olaepoci")
    labels = domain.encode("ascii").decode("idna").lower().translate(mapping).split(".")
    similar = any(brand in x or difflib.SequenceMatcher(None, brand, x).ratio() >= .86
                  for x in labels)
    if similar:
        return finding("sender", "suspicious", "Brand-like sender outside the reviewed domain.",
                       30)
    return finding("sender", "unverified", "Different sender domain. Check agency affiliation.")


RULES = (
    (35, "Upfront fee request", r"\b(?:pay|send|transfer|deposit|submit|remit)\b(?!\s+(?:is|rate|range|starts|of)\b).{0,45}?"
     r"(?:\b(?:fee|deposit|payment|money|inr|rs)\b|[₹$]\s*\d)|"
     r"\b(?:registration|training|processing|equipment) fee (?:is )?(?:required|mandatory)"),
    (45, "Credential request", r"\b(?:send|share|provide|submit|enter)\b.{0,36}"
     r"\b(?:otp|password|one.time (?:code|password)|pin)\b"),
    (15, "Selection without assessment", r"\b(?:guaranteed (?:selection|job)|no interview required|"
     r"selected without (?:an )?interview)\b"),
    (10, "Pressure to act quickly", r"\b(?:act now|immediately|within \d+ (?:minutes|hours))\b"),
    (10, "Vague role or duties", r"\b(?:(?:easy|simple|flexible|online|remote|"
     r"work from home)\s+){1,3}(?:opportunity|tasks?|jobs?|work|position)\b|"
     r"\b(?:role|position|job title)\s*:\s*(?:unspecified|various roles|multiple positions)\b"),
    (20, "Unusually attractive promise", r"\b(?:guaranteed (?:income|earnings|profits?)|"
     r"(?:high|excellent|huge) (?:pay|income|salary|earnings) (?:for|with) (?:little|minimal|no|easy)|"
     r"(?:earn|make|get paid)\b.{0,20}(?:[₹$£€]|rs\b|inr|usd)\s*[\d,]+.{0,42}"
     r"(?:daily|per day|a day|an hour|per hour|minutes|no experience|no effort|hours? a day))"),
    (15, "Request to move off official channels", r"\b(?:message|dm|add|contact|ping|join|"
     r"switch|move|continue|connect|chat|reply|text|reach|apply|interview|send)\b.{0,45}"
     r"\b(?:whats\s?app|telegram|signal|wechat|personal (?:email|number)|private chat)\b|"
     r"\b(?:whats\s?app|telegram) (?:me|us|only)\b"),
)


def unusual(quote):
    """Avoid treating ordinary pay rates as suspicious merely for stating an amount."""
    if re.search(r"guaranteed|no (?:effort|experience)|little|minimal|minutes|hours? a day", quote, re.I):
        return True
    amount = re.search(r"([₹$£€]|rs|inr|usd)\s*([0-9][0-9,]{0,14})", quote, re.I)
    if not amount:
        return False
    hourly = "hour" in quote.lower()
    rupees = amount[1].lower() in ("₹", "rs", "inr")
    threshold = (5000 if hourly else 10000) if rupees else (200 if hourly else 1000)
    return int(amount[2].replace(",", "")) >= threshold


def highlights(text):
    """Offsets into the original message, shared by scoring and highlighting."""
    spans = []
    for sentence in re.finditer(r"(?:[^.!?;\n]|\.(?=\d))+", text):
        for points, label, pattern in RULES:
            for match in re.finditer(pattern, sentence.group(), re.I):
                before = sentence.group()[max(0,match.start()-45):match.start()]
                quote = match[0]
                if re.search(r"\b(?:never|not|no need to|don['’]t|avoid|beware of|won['’]t)\b[^.,]*$",
                             before, re.I):
                    continue
                if re.search(r"\b(?:no fees?|without payment|not required|never|do not)\b", quote, re.I):
                    continue
                if label == "Upfront fee request" and re.search(
                        r"\b(?:we (?:will )?|employer )$|\b(?:salary|hourly|annual|base) $", before, re.I):
                    continue
                if label == "Unusually attractive promise" and not unusual(quote):
                    continue
                if label == "Pressure to act quickly" and re.search(
                        r"\b(?:start|join|available|respond to you|contact you)\s*$", before, re.I):
                    continue
                start = sentence.start() + match.start()
                spans.append(dict(start=start, end=start+len(quote), label=label, points=points))
    return sorted(spans, key=lambda s:s["start"])


def indicators(message):
    seen = set()
    for span in highlights(message):
        if span["label"] in seen:
            continue
        seen.add(span["label"])
        item = finding("message", "suspicious", span["label"], span["points"], "local message")
        item["span"] = [span["start"], span["end"]]
        yield item


def report(items, mode):
    score = min(100, sum(i["points"] for i in items))
    supported = {i["check"] for i in items if i["state"] == "supported"}
    gaps = sorted({"registry", "employer", "sender", "vacancy"} - supported)
    if score >= 60:
        label = "Very high risk"
    elif score >= 35:
        label = "High risk"
    elif score:
        label = "Caution"
    elif gaps:
        label = "Inconclusive"
    else:
        label = "Few detected indicators"
    return dict(mode=mode, risk=label, heuristic_points=score, unresolved=gaps,
                evidence=items, warning="Points are not a probability. No offer is guaranteed safe.",
                advice="Verify independently through the employer. Do not pay or share credentials.")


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
