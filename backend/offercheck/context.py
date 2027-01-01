"""Local, untrusted suggestions. Never accept a model score or executable instruction."""
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
import json
import re
import subprocess
import sys
from .opportunity import DURATION
from .case import describe_fields, valid_suggestion
from .language import suggestion_matches, NEGATION

MODEL = Path(__file__).resolve().parents[2] / ".venv" / "offercheck-context"
EMPLOYMENT = re.compile(r"\b(?:full[ -]?time|part[ -]?time|temporary|permanent|"
                        r"internship|freelance|contract(?:ual)?|casual|seasonal)\b", re.I)
VAGUE = re.compile(r"(?:(?:an?|the|easy|flexible|online|remote|simple|work from home|"
                   r"home based|exciting|new|paid|job|work|part time|full time|"
                   r"business|employment|career|available|unspecified) )*"
                   r"(?:opportunity|job|work|role|position|tasks?|vacancy|opening|offer|"
                   r"openings|work from home|remote|online|various roles|multiple positions)", re.I)


def organization_label(value, company=""):
    normalized=" ".join(value.casefold().split())
    return bool(normalized and (normalized==company.strip().casefold() or re.search(
        r"\b(?:university|college|institute|academy|corporation|inc|llc|ltd|limited|labs|"
        r"systems|technologies|solutions|foundation|company|school|enterprises|group)\b",normalized)))


def occupation(title):
    if re.search(r"(?i)\b(?:eligible|eligibility|open to|applicants? must|students? (?:only|may|can|in|from|pursuing|enrolled)|"
                 r"(?:undergraduate|graduate|college|university|full.time|first.year|second.year|final.year|current) students?\b|"
                 r"students$|student$|undergraduates?$|freshers?$)\b",title.strip()):
        return ""
    if re.fullmatch(r"(?i)contract (?:manager|administrator|specialist|analyst)", title.strip()):
        return title.strip()
    cleaned = EMPLOYMENT.sub(" ", DURATION.sub(" ", title))
    cleaned = re.sub(r"(?i)\b(?:for|duration|period)\s*[:–—-]?\s*$", "", cleaned)
    residual = re.sub(r"(?i)\b(?:duration|period|for|to|months?|paid|unpaid|program(?:me)?|training|intern|remote|fixed.term|flexible|\d+|hours?|job|position|role|opportunity|and|on.site|hybrid|permanent|temporary)\b", "", cleaned)
    if not re.search(r"\w", residual):
        return ""
    cleaned = " ".join(cleaned.split()).strip(" -–—,()/")
    if VAGUE.fullmatch(cleaned.replace("-", " ")):
        return ""
    return cleaned


def dated_message(text, today=None):
    """Do not compare old or ambiguous dated correspondence with today's vacancies."""
    today = today or date.today()
    for match in re.finditer(r"(?im)^[ \t]*(?:date|sent|sent on|received|offer date|date issued|issued on|dated|sent date)[ \t]*[:：][ \t]*(?:\r?\n[ \t]*)?([^\r\n]+)", text):
        value = re.sub(r"(?i)^(?:mon|tue|wed|thu|fri|sat|sun)\w*,?\s+", "", match[1].strip())
        value = re.split(r"(?i)\s+at\s+",value)[0]
        try:
            day = date.fromisoformat(value[:10])
        except ValueError:
            try:
                day = parsedate_to_datetime(value).date()
            except (ValueError, TypeError, OverflowError):
                day = None
                for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
                    try:
                        day = datetime.strptime(value, fmt).date()
                        break
                    except ValueError:
                        pass
        if day is None or not -1 <= (today-day).days <= 30:
            return match.span(1)
    # Forwarded mail often has an inline date without a Date header.
    quoted = re.search(r"(?im)^[ >]*On[ \t]+([^\r\n]{1,100}?\b(?:19|20)\d{2}\b)[^\r\n]*wrote:", text)
    if quoted:
        return quoted.span(1) if dated_message("Date: "+quoted[1],today) else None
    return None


def archive_year(text):
    span = dated_message(text)
    years = re.findall(r"\b(?:19|20)\d{2}\b", text[slice(*span)]) if span else []
    if len(years) == 1 and int(years[0]) <= date.today().year:
        return years[0]
    return None


def model_rows(text):
    if (not text.strip() or sys.platform != "darwin" or MODEL.resolve() != MODEL
            or not MODEL.is_file()):
        return None
    try:
        result = subprocess.run([str(MODEL)], input=text.encode(), timeout=13,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                cwd=MODEL.parent, env={"TMPDIR": str(MODEL.parent)}, check=True)
        rows = json.loads(result.stdout)
        if isinstance(rows, list) and len(rows) <= 11:
            return rows
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    return None


SUGGESTIONS = {
    "vague_role": "Unclear responsibilities", "promise": "Unusual reward",
    "off_channel": "Move to another channel", "payment": "Payment language",
    "credentials": "Sensitive information request", "pressure": "Time pressure"
}


def enrich(text, result, rows):
    """Add only literal, traceable suggestions. No model-generated prose leaves this boundary."""
    fields, spans = result["fields"], result["spans"]
    result["engine"] = "rules" if rows is None else "on-device"
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        key, quote = row.get("kind"), row.get("quote")
        if not isinstance(key, str) or not isinstance(quote, str) or not 2 <= len(quote) <= 100:
            continue
        start = text.find(quote)
        if start < 0 or any(not c.isprintable() for c in quote) or quote != quote.strip():
            continue
        end = start + len(quote)
        if key in SUGGESTIONS:
            if not suggestion_matches(key,quote):
                continue
            if any(s["start"] < end and start < s["end"] for s in spans):
                continue
            if re.search(NEGATION, re.split(r"[.;!?\n]",text[max(0,start-55):start])[-1]+quote, re.I):
                continue
            spans.append(dict(start=start, end=end, label=SUGGESTIONS[key], kind=key, advisory=True))
        elif key in ("company", "title", "location", "reference", "employment"):
            if not valid_suggestion(key,quote,text,result,start):
                continue
            if key in fields or key in result["ambiguous"] or re.search(r"[@:/<>]", quote):
                continue
            line=text[text.rfind("\n",0,start)+1:start]
            if re.match(r"(?i)^[ >]*(?:from|sender|sent by|reply[ -]?to|from address)(?:\s*[:：–-]|\s+)",line):
                continue
            if key=="title" and re.search(r"(?i)\b(?:eligibility|eligible|open to|available to|who can apply)\b",line):
                continue
            if key=="location":
                from .assessment import lookup
                if (organization_label(quote,fields.get("company","")) or lookup(quote,"")[0]
                        or not re.search(r"(?i)(?:\b(?:in|near|at|location|based|city|country)\b|,)\s*[:–-]?\s*$",line)):
                    continue
            if key == "title" and occupation(quote) != quote:
                continue
            if key == "employment" and not EMPLOYMENT.fullmatch(quote):
                continue
            if key == "reference" and not re.fullmatch(r"(?=.*\d)[A-Za-z0-9][A-Za-z0-9-]{2,30}", quote):
                continue
            fields[key] = quote
            result.setdefault("suggested", []).append(key)
    spans.sort(key=lambda s:s["start"])
    return describe_fields(text,result)
