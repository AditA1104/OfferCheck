"""On-device text review and optional macOS Vision helper."""
import re
import subprocess
import sys
from pathlib import Path

from .assessment import public_term, domain_ascii, highlights, lookup, research_terms, partner_candidate
from .opportunity import profile
from .case import JOB_LABEL, describe_fields, entities, valid_reference
from .context import EMPLOYMENT, organization_label, occupation, dated_message, archive_year

HELPER = Path(__file__).resolve().parents[2] / ".venv" / "offercheck-vision"
MAX_IMAGE = 5 * 1024 * 1024


def available():
    return sys.platform == "darwin" and HELPER.resolve() == HELPER and HELPER.is_file()


class VisionUnavailable(Exception):
    """The local recognizer could not run. Never retry with an online service."""


PDF = HELPER.with_name("offercheck-pdf")


def pdf_available():
    return sys.platform == "darwin" and PDF.resolve() == PDF and PDF.is_file()


def pdf_text(data):
    if not pdf_available() or len(data) > MAX_IMAGE or not data.startswith(b"%PDF-"):
        raise ValueError
    return read_text(PDF, data)


def recognize(data):
    if not available() or len(data) > MAX_IMAGE or not data.startswith(
            (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ValueError
    return read_text(HELPER, data)


def read_text(helper, data):
    try:
        result = subprocess.run([str(helper)], input=data, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=16, check=True,
                                cwd=helper.parent, env={"TMPDIR": str(helper.parent)})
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
    # Compare labels and narrative claims. Never infer a company from an email or URL.
    # Join a split label and value for OCR parsing only. Score the untouched text.
    original = text
    info=profile(original)
    from .opportunity import NON_WORK, field_text, negated
    text=field_text(original)
    roles_by_type=entities(text,info)
    text = re.sub(r"(?im)^[ >]*(?:from|sent by|sender|reply[ -]?to|from address)[ \t]*[:：–-][ \t]*", "From: ", text)
    text = re.sub(r"(?im)^[ \t]*from[ \t]+(?=[^\n]{0,80}@)", "From: ", text)
    text = re.sub(r"(?im)^([ \t]*(?:company|employer|job title|role|position|location|job id|from|sender|reply-to))[ \t]*[:：]", r"\1:", text)
    text = re.sub(r"(?im)^([ \t]*(?:company|employer|job title|role|position|location|job id|from|"
                  r"sender|reply-to):)[ \t]*\r?\n(?![ \t]*[a-z -]{2,20}:)[ \t]*", r"\1 ", text)
    # Strip formatting around labels while preserving the original message for all offsets.
    text = re.sub(r"(?im)^[ \t]*(?:[-*•]\s+)?(?:\*\*)?(position|job title|role|employer|company|location)"
                  r"(?:\*\*)?[ \t]*[:：–—-](?:\*\*)?[ \t]*",r"\1: ",text)
    text = re.sub(r"(?i)(?:[|;][ \t]*|(?<![ \t])[ \t]{2,})(?=(?:position|role|company|employer|location|eligibility)\s*:)", "\n", text)
    fields = {}
    ambiguous = []
    def record(key, values):
        unique = {}
        for value in values:
            if key == "title":
                value = occupation(value)
            if value:
                employer = lookup(value, "")[0] if key == "company" else None
                unique[employer.brand.casefold() if employer else value.casefold()] = value
        values = unique
        if len(values) == 1:
            fields[key] = next(iter(values.values()))
        elif values:
            ambiguous.append(key)

    for key, label in (("company", "company(?: name)?|employer|organi[sz]ation|(?:program(?:me)? )?organi[sz]er|hosted by|conducted by"),
                       ("title", "job title|position|role|designation"),
                       ("location", "location|work location|job location")):
        values = re.findall(r"^[ \t]*(?:" + label + r")[ \t]*[:–-][ \t]*([^\n\r]{1,100})$",
                            text.replace("\r", ""), re.I | re.M)
        record(key, [s.strip() for s in values if not re.search(r"[@:/<>]", s)])
    labelled_title="title" in fields and bool(re.search(r"(?im)^\s*position:",text))
    if info["program"] and roles_by_type.get("organizer"):
        fields.pop("company",None)
        if "company" in ambiguous:
            ambiguous.remove("company")
        record("company",[original[slice(*span)].strip() for span in roles_by_type["organizer"]
                          if public_term(original[slice(*span)].strip())])
    roles, companies, locations, affiliations = [], [], [], []
    for row in text.splitlines():
        if re.match(r"(?i)^\s*From:",row):
            continue
        # Agency claims are candidates only. Never treat a partner list as the employer.
        for claim in re.finditer(r"(?i:\b(?:on behalf of|representing|affiliated with|recruiting for|"
                                 r"acting for|employed by|working for|recruiter (?:at|with|from)|representative (?:of|at)|"
                                 r"represent|affiliation\s*:)\s+)(?:the )?"
                                 r"([A-Z][\w&’-]*(?:[ \t]+(?:[A-Z][\w&’-]*|of|&)){0,6})",row):
            value=re.sub(r"(?i) (?:hr|recruiting|hiring|recruitment|talent acquisition)(?: team| department)?$","",claim[1].strip())
            if (public_term(value) and not re.search(r"(?i)\b(?:not|never|no|without)\b[^.;,]*$",row[:claim.start()])
                    and not re.match(r"(?i)\s*(?:and |& |, [A-Z][\w-]+ (?:and|&))",row[claim.end():])
                    and not re.search(r"(?i)\b(?:team|office|department|students?|recruiter|hiring|recruitment|hr)\b",value)):
                affiliations.append(value)
        organizer = re.match(r"(?i)^([\w &’'-]{2,65}?) (?:invites|presents|is offering|offers|is conducting) "
                             r"(?=.{0,90}\b(?:training|course|program(?:me)?|internship|bootcamp)\b)", row.strip())
        if organizer and organizer[1].casefold() not in {"we", "our team", "the company"}:
            companies.append(organizer[1].strip())
        match = re.search(r"(?:offer(?: letter)?(?: for)?[: –-]+|position of |role of |"
                          r"selected for (?:the )?|we are hiring (?:an? )?|we (?:are pleased to )?offer you (?:the |an? )?(?:position of )?|interview for (?:the )?)([\w +#&-]{2,70}?)"
                          r"(?: role| position)? (?:at|with) ([\w &'’-]{2,65}?)"
                          r"(?: (?:based |located )?in ([\w -]{2,45}))?"
                          r"(?=[.,!]|$)", row.strip(), re.I)
        if match:
            roles.append(match[1].strip())
            companies.append(match[2].strip())
            if match[3]:
                locations.append(match[3].strip())
    if info["program"] and not companies and "company" not in fields:
        for m in re.finditer(r"(?m)\b([A-Z][\w’'-]*(?: (?:of|[A-Z][\w’'-]*)){0,3} (?:University|College|Institute))"
                             r"(?=['’]s (?:course|program)| (?:offers|presents|provides|teaches|hosts)\b)",text):
            companies.append(m[1])
    # Accept a literal reviewed publisher in a heading next to a course code.
    # A third-party platform link or a domain in the message cannot supply the institution.
    if not companies and not fields.get("company") and info["kind"]=="Standalone educational course":
        from .providers import PUBLIC_HOSTS
        for a,b in info["claims"].get("course_code",[]):
            heading=original[original.rfind("\n",0,a)+1:a].strip()
            for owner in set(PUBLIC_HOSTS.values()):
                if not owner.endswith((" University"," College"," Institute")):
                    continue
                alias=owner.rsplit(" ",1)[0]
                match=re.fullmatch(r"(?i)(?:subject: |course: )?("+re.escape(owner)+"|"+re.escape(alias)+r")(?:['’]s)?[ –:—-]*",heading)
                if match:
                    companies.append(match[1])
    if not companies and "company" not in fields and "company" not in ambiguous and not info["program"]:
        companies=affiliations
    if info["program"] and roles_by_type.get("organizer") and fields.get("company"):
        companies=[]
    if info["program"] and not companies and not fields.get("company") and info["claims"].get("program"):
        from .assessment import EMPLOYERS
        program=original[slice(*info["claims"]["program"][0])]
        companies=[e.brand for e in EMPLOYERS if program.casefold().startswith(e.brand.casefold()+" ")]
    if labelled_title:
        roles=[]
    for key, values in (("company", companies), ("title", roles), ("location", locations)):
        if key not in ambiguous and values:
            if key in fields:
                values.append(fields.pop(key))
            record(key, values)
    location=fields.get("location","")
    if location and (organization_label(location,fields.get("company","")) or lookup(location,"")[0]
                     or location.casefold() in {v.casefold() for v in affiliations}):
        fields.pop("location")
    # A schedule alone is not a job title. Preserve an explicit occupation when present.
    employment = [m[0] for m in EMPLOYMENT.finditer(text) if not negated(text,m.start())
                  and not re.match(r"(?i)contract (manager|administrator|specialist|analyst)",text[m.start():])]
    if employment:
        record("employment", employment)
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
    record("reference",[m[1] for m in JOB_LABEL.finditer(text)
                        if valid_reference(m[1],info,text)])
    if info["kind"] in NON_WORK:
        for key in ("employment","title"):
            fields.pop(key,None)
            if key in ambiguous:
                ambiguous.remove(key)
    if info["program"]:
        info["terms"] = research_terms(info, original)
        if "partner" not in info["terms"]:
            info["partner_option"] = partner_candidate(info, original)
    return describe_fields(original, {"opportunity": info, "entities":roles_by_type, "fields": fields, "ambiguous": ambiguous, "spans": highlights(original),
            "historical": bool(dated_message(original)), "archive_year": archive_year(original)})
