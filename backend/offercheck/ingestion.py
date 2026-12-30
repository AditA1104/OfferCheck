"""On-device text review and optional macOS Vision helper."""
import re
import subprocess
import sys
from pathlib import Path

from .assessment import domain_ascii, highlights
from .context import EMPLOYMENT, occupation, dated_message

HELPER = Path(__file__).resolve().parents[2] / ".venv" / "offercheck-vision"
MAX_IMAGE = 5 * 1024 * 1024


def available():
    return sys.platform == "darwin" and HELPER.resolve() == HELPER and HELPER.is_file()


class VisionUnavailable(Exception):
    """The local recognizer could not run. Never retry with an online service."""


def recognize(data):
    if not available() or len(data) > MAX_IMAGE or not data.startswith(
            (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ValueError
    try:
        result = subprocess.run([str(HELPER)], input=data, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=16, check=True,
                                cwd=HELPER.parent, env={"TMPDIR": str(HELPER.parent)})
    except subprocess.CalledProcessError as error:
        if error.returncode == 5:
            raise VisionUnavailable from None
        raise ValueError from None
    except (OSError, subprocess.TimeoutExpired):
        raise VisionUnavailable from None
    text = result.stdout.decode("utf-8").strip()
    if not text or len(text) > 8000:
        raise ValueError
    return text


def extract(text):
    # Prefer explicit labels. Never infer a company from an email or URL.
    # Join a split label and value for OCR parsing only. Score the untouched text.
    original = text
    text = re.sub(r"(?im)^([ \t]*(?:company|employer|job title|role|location|job id|from|"
                  r"sender|reply-to):)[ \t]*\r?\n[ \t]*(?![a-z -]{2,20}:)", r"\1 ", text)
    fields = {}
    ambiguous = []
    def record(key, values):
        values = {s.casefold(): s for s in values if s}
        if len(values) == 1:
            fields[key] = next(iter(values.values()))
        elif values:
            ambiguous.append(key)

    for key, label in (("company", "company(?: name)?|employer|organization"),
                       ("title", "job title|position|role|designation"),
                       ("location", "location|work location|job location")):
        values = re.findall(r"^[ \t]*(?:" + label + r")[ \t]*[:–-][ \t]*([^\n\r]{1,100})$",
                            text.replace("\r", ""), re.I | re.M)
        record(key, [s.strip() for s in values if not re.search(r"[@:/<>]", s)])
    roles, companies, locations = [], [], []
    for row in text.splitlines():
        match = re.search(r"(?:offer(?: letter)?(?: for)?[: –-]+|position of |role of |"
                          r"selected for (?:the )?|we are hiring (?:an? )?)([\w +#&-]{2,70}?)"
                          r"(?: role| position)? (?:at|with) ([\w &'’-]{2,65}?)"
                          r"(?: (?:based |located )?in ([\w -]{2,45}))?"
                          r"(?=[.,!]|$)", row.strip(), re.I)
        if match:
            roles.append(match[1].strip())
            companies.append(match[2].strip())
            if match[3]:
                locations.append(match[3].strip())
    for key, values in (("company", companies), ("title", roles), ("location", locations)):
        if key not in fields and key not in ambiguous:
            record(key, values)
    # A schedule alone is not a job title. Preserve an explicit occupation when present.
    employment = EMPLOYMENT.findall(re.sub(r"(?i)contract (manager|administrator|specialist|analyst)", "", text))
    if employment:
        record("employment", employment)
    if "title" in fields:
        title = occupation(fields.pop("title"))
        if title:
            fields["title"] = title
        elif roles and "title" not in ambiguous:
            record("title", [occupation(s) for s in roles])
    domains = []
    for line in re.findall(r"^[ \t]*(?:from|sender|reply-to)[ \t]*:[ \t]*([^\r\n]+)", text, re.I | re.M):
        line = re.sub(r"[ \t]*@[ \t]*", "@", line)
        line = re.sub(r"(?<=\w)[ \t]*\.[ \t]*(?=\w)", ".", line)
        for domain in re.findall(r"@([\w.-]+)", line):
            try:
                domains.append(domain_ascii(domain.rstrip(".")))
            except ValueError:
                continue
    record("domain", domains)
    record("reference", re.findall(r"\b(?:job\s*(?:id|ref(?:erence)?|number|#)|"
                                    r"requisition(?: id)?|ref(?:erence)?)\s*[:#-]?\s*"
                                    r"([A-Z0-9][A-Z0-9-]{2,30})(?![\w-])", text, re.I))
    if "reference" in fields and not re.search(r"\d", fields["reference"]):
        del fields["reference"]
    return {"fields": fields, "ambiguous": ambiguous, "spans": highlights(original),
            "historical": bool(dated_message(original))}
