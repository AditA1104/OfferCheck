"""Local case normalization. Only approved research_fields may leave the backend."""
from dataclasses import dataclass
import re

from .opportunity import profile, DURATION, NON_WORK, field_text, negated

JOB_LABEL = re.compile(
    r"(?i)\b(?:(?:job|vacancy|posting|position)\s*(?:id|ref(?:erence)?|number|code|#)|"
    r"requisition(?:\s*(?:id|number|no\.?|#))?|req\.?\s*(?:id|number|#))"
    r"[ \t]*(?:[:：#–—-][ \t]*)?([a-z0-9][a-z0-9-]{2,30})(?=[ \t\r\n;)]|[,.](?!\d)|$)")
DATE_ID = re.compile(r"(?i)(?:(?:19|20)\d\d(?:-?\d\d?-?\d\d?)?|\d\d?-\d\d?-(?:\d\d){1,2}|"
                     r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*-?\d{1,4})")
ENTITY_LABELS = {
    "employer": "employer|hiring company|company",
    "organizer": "organi[sz]er|offered by|institution|university|school|provider",
    "platform": "platform|hosted on|learning platform|enrollment platform",
    "recruiter": "recruiter|recruiting agency|staffing agency|recruitment agency",
    "sender": "from|sender|sent by",
    "certificate": "certificate|certification|credential",
    "location": "location|work location|program location|job location",
}


def entities(text, info):
    """Offsets only. A sender, platform or partner is never promoted to employer."""
    roles = {}
    for key, label in ENTITY_LABELS.items():
        for m in re.finditer(r"(?im)^[ \t]*(?:"+label+r")[ \t]*[:：–—-][ \t]*([^\n\r<]{1,100})",text):
            if "@" not in m[1] and m[1].strip():
                roles.setdefault(key,[]).append([m.start(1),m.start(1)+len(m[1].rstrip())])
                if len(roles[key])==4:
                    break
    for key in ("affiliation","partnerships","program","issuer","course_code","deadline"):
        if key in info["claims"]:
            roles[key]=info["claims"][key]
    return roles


def valid_reference(value, info, text="", *, explicit=False):
    if not isinstance(value,str) or not re.fullmatch(r"(?i)(?=[a-z0-9-]*\d)[a-z0-9][a-z0-9-]{2,30}",value):
        return False
    if info["kind"] in NON_WORK or DATE_ID.fullmatch(value) or DURATION.fullmatch(value):
        return False
    if re.fullmatch(r"(?i)(?:USD|INR|EUR|CAD|GBP|AUD|RS)-?\d+|\d+(?:k|hrs?|days?|weeks?|months?|years?)",value):
        return False
    if any(re.search(r"(?i)(?<!\w)"+re.escape(value)+r"(?!\w)",text[slice(*span)])
           for key in ("program","course_code","eligibility","qualifications","deadline")
           for span in info["claims"].get(key,[])):
        return False
    if explicit and not any(m[1].casefold()==value.casefold() for m in JOB_LABEL.finditer(text)):
        return True
    for match in JOB_LABEL.finditer(text):
        if match[1].casefold()!=value.casefold():
            continue
        after=text[match.end():match.end()+22]
        if re.match(r"(?i)[ \t-]*(?:days?|weeks?|hours?|months?|years?|students?|USD|INR|EUR|GBP|credits?)\b",after):
            continue
        return True
    return False


def valid_suggestion(key, quote, text, result, start):
    info=result["opportunity"]
    if field_text(text)[start:start+len(quote)]!=quote or (key=="employment" and negated(text,start)):
        return False
    if key=="reference":
        # An AI quote cannot supply the absent job label.
        return valid_reference(quote,info,text)
    if key not in ("company","title","employment","location"):
        return False
    blocked={"sender","recruiter","platform","certificate","issuer","partnerships","course_code","deadline"}
    if key!="location":
        blocked.add("location")
    if key!="company":
        blocked.update(("employer","organizer","affiliation"))
    if any(a<=start<b for role in blocked for a,b in result.get("entities",{}).get(role,[])):
        return False
    if key in ("title","employment") and info["kind"] in NON_WORK:
        return False
    if key=="title":
        if any(a<=start<b for k in ("program","duration","qualifications","eligibility")
               for a,b in info["claims"].get(k,[])):
            return False
        if not re.search(r"(?i)\b(?:role|position|vacancy|job title|hiring|seeking|opening for|offer for|as an?)\b",
                         text[max(0,start-48):start].split("\n")[-1]):
            return False
    if key=="company":
        if not re.search(r"(?i)\b(?:employer|company|organizer|institution|university|college|hiring|offers?|"
                         r"needs?|invites?|presents?|recruiting|on behalf of|working for|employed by)\b",
                         text[text.rfind("\n",0,start)+1:].split("\n",1)[0]):
            return False
    return True


def describe_fields(text, result):
    fields=result["fields"]
    sources={}
    for key,value in fields.items():
        match=re.search(re.escape(value),text,re.I)
        method="suggestion" if key in result.get("suggested",[]) else "extracted"
        if match and method=="extracted":
            prefix=text[text.rfind("\n",0,match.start())+1:match.start()]
            if re.search(r"[:：–—-]\s*(?:\*\*)?\s*$",prefix) or key=="reference":
                method="labelled"
        sources[key]=dict(method=method,confidence="high" if method=="labelled" else "review",
                          span=list(match.span()) if match else None)
    result["field_sources"]=sources
    return result


@dataclass(frozen=True)
class ReviewedCase:
    company: str
    title: str
    domain: str
    reference: str
    info: dict
    ignored: tuple

    @classmethod
    def read(cls,company,title,domain,reference,message,info=None):
        from .assessment import domain_ascii, public_term
        from .context import occupation
        info=info or profile(message)
        company=company.strip()
        cleaned=occupation(title.strip()) if len(title)<=120 else ""
        sender=domain.strip()
        ignored=[]
        if sender:
            try:
                if len(sender)>253:
                    raise ValueError
                sender=domain_ascii(sender)
                sender.encode("ascii").decode("idna")
            except (ValueError,UnicodeError):
                sender=""
                ignored.append("sender domain")
        if title and (not cleaned or not public_term(cleaned) or info["kind"] in NON_WORK):
            cleaned=""
            ignored.append("occupation")
        if company and not public_term(company) and (cleaned or info["claims"].get("program")):
            company=""
            ignored.append("organization name")
        reference=reference.strip()
        if reference and not valid_reference(reference,info,message,explicit=True):
            reference=""
            ignored.append("job reference")
        return cls(company,cleaned,sender,reference,info,tuple(ignored))
