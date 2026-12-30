"""Local, untrusted suggestions. Never accept a model score or executable instruction."""
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
import json
import re
import subprocess
import sys

MODEL = Path(__file__).resolve().parents[2] / ".venv" / "offercheck-context"
EMPLOYMENT = re.compile(r"\b(?:full[ -]?time|part[ -]?time|temporary|permanent|"
                        r"internship|freelance|contract(?:ual)?|casual|seasonal)\b", re.I)
VAGUE = re.compile(r"(?:(?:an?|the|easy|flexible|online|remote|simple|work from home|"
                   r"home based|exciting|new|paid|job|work|part time|full time|"
                   r"business|employment|career|available|unspecified) )*"
                   r"(?:opportunity|job|work|role|position|tasks?|vacancy|opening|offer|"
                   r"openings|work from home|remote|online|various roles|multiple positions)", re.I)


def occupation(title):
    if re.fullmatch(r"(?i)contract (?:manager|administrator|specialist|analyst)", title.strip()):
        return title.strip()
    cleaned = EMPLOYMENT.sub(" ", title)
    cleaned = " ".join(cleaned.split()).strip(" -–,()/")
    if VAGUE.fullmatch(cleaned.replace("-", " ")):
        return ""
    return cleaned


def dated_message(text, today=None):
    """Do not compare old or ambiguous dated correspondence with today's vacancies."""
    today = today or date.today()
    for match in re.finditer(r"(?im)^[ \t]*(?:date|sent|sent on|received|offer date):[ \t]*([^\r\n]+)", text):
        value = match[1].strip()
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
        if day is None or not 0 <= (today-day).days <= 30:
            return match.span(1)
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
            if any(s["start"] < end and start < s["end"] for s in spans):
                continue
            if re.search(r"\b(?:never|not|avoid|don't)\b", text[max(0,start-22):end], re.I):
                continue
            spans.append(dict(start=start, end=end, label=SUGGESTIONS[key], advisory=True))
        elif key in ("company", "title", "location", "reference", "employment"):
            if key in fields or key in result["ambiguous"] or re.search(r"[@:/<>]", quote):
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
    return result
