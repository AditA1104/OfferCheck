"""Local claims are offsets only. Research topics are fixed public vocabulary."""
import re
from .language import AFFILIATION, deadline, economics

DURATION = re.compile(r"\b(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
                      r"(?:\s*(?:[-–—/]|to)\s*(?:\d{1,3}|\w{3,8}))?[ -]*(?:days?|weeks?|months?|mos?|years?|hrs?|hours?)\b", re.I)
TRAIN = r"\b(?:training|tuition|courses?|bootcamp|certification|workshop)\b"
WORK = r"\b(?:internships?|employment|hiring|job|recruitment|placement|salary|stipend)\b"
FEE = r"\b(?:fees?|tuition|enroll?ment charge|course cost|(?<!direct )deposit|payment (?:is )?(?:required|mandatory))\b"
GUARANTEE = (r"\b(?:(?:guaranteed?|assured|100%) (?:a |full.time )?(?:job|placement|employment|internship)"
             r"|(?:job|placement|employment|internship) (?:is )?(?:guaranteed?|assured))\b")
NON_WORK = {"Standalone educational course", "Open-source contributor program",
            "Mentorship program", "Fellowship", "Scholarship", "Non-employment program"}


def field_text(text):
    """Mask greetings and signatures without moving any source offsets."""
    # Preserve source offsets in formatted announcements copied from group chats.
    # Only mask decorations around a label, never punctuation within its value.
    decorated=r"(?im)^[ \t]*(?:[•*-][ \t]+)?(?:\*\*)?[a-z][a-z ]{1,30}(?:\*\*)?[ \t]*[:：–—](?:\*\*)?"
    text=re.sub(decorated,lambda m:re.sub(r"[•*-]"," ",m[0]),text)
    end=re.search(r"(?im)^[ \t]*(?:--|(?:best |kind |warm )?regards|best wishes|sincerely|yours sincerely|thanks and regards|sent from my .+)[,! \t]*\r?$",text)
    if end and text[:end.start()].strip():
        text=text[:end.start()]+" "*(len(text)-end.start())
    return re.sub(r"(?im)^[ \t]*(?:(?:dear|hello|hi)\b[^\n]{0,65}[,!]|[^\n]{0,80}\b(?:bulletin|newsletter|mailing list|digest))\s*$",
                  lambda m:re.sub(r"[^\n]"," ",m[0]),text)


def negated(text,start):
    return bool(re.search(r"(?i)\b(?:not|neither|no|without|isn['’]t)\s+(?:(?:an?|any|paid|formal|considered|constitute|include|provide|employment|jobs?|internships?|or|nor|and|offer|of)\b[\s,/-]+){0,8}$",
                          text[max(0,start-90):start]))


PATTERNS = {
    "program": r"^[ \t]*(?:program(?:me)?(?: name)?|course(?: name)?|bootcamp|internship name|fellowship|scholarship|mentorship program|contributor program|opportunity name)[ \t]*[:：–—-][ \t]*([^\n\r]{2,100})\r?$",
    "affiliation": AFFILIATION,
    "region": r"^[ \t]*(?:program(?:me)? |internship |work )?location[ \t]*[:：][ \t]*[a-z][a-z ,.-]{1,50}$",
    "recruiter": r"^[ \t]*(?:recruiter|recruiting agency|staffing agency|recruitment agency)[ \t]*[:：][^@\n]{2,80}",
    "conditions": r"\b(?:complete|pass|earn|achieve|score|finish)\b[^.;\n]{0,55}\b(?:assignments?|coursework|exams?|assessments?|projects?|quizzes)\b",
    "issuer": r"\b(?:certificate|certification|credential)s? (?:is |will be )?(?:issued |awarded |provided )?(?:by|from) [^.;\n]{2,65}",
    "refund": r"\b(?:refunds?|refundable|non-refundable)\b[^.;\n]{0,55}",
    "eligibility": r"\b(?:eligible|eligibility|qualify|open to|available to)\b[^.;\n]{0,70}",
    "conditional": r"\b(?:pay|payment|fees?|deposit|tuition)\b[^.;\n]{0,45}\b(?:required|mandatory|to secure|to get|to start|before|to obtain)\b[^.;\n]{0,35}\b(?:work|employment|job|internship|joining|interview|offer)\b",
    "compensation": r"\b(?:salary|stipend|compensation|pay rate|remuneration|unpaid)\b[^.;\n]{0,65}",
    "fees": FEE + r"[^.;\n]{0,60}",
    "partnerships": r"\b(?:partners?(?:hips?)?|partnered|affiliated|affiliations?|collaboration|in association)\b[^.;\n]{0,100}",
    "qualifications": r"\b(?:qualifications?|eligibility|degrees?|certifi(?:cates?|cations?|ed)|accredited)\b[^.;\n]{0,80}",
    "placement": GUARANTEE,
    "channel": r"\b(?:google forms?|forms\.gle|docs\.google\.com/forms|typeform|microsoft forms?|forms\.office\.com|external form|application (?:form|portal)|apply (?:via|through|at|by) [^;\n]{1,55})\b",
}
ORG = "official website organization recruitment careers"
ADVISORIES = "archived and current independent recruitment reviews scam advisories"
PROGRAM = "official program application contact"
COST = "program fees refund policy"
GATE = "internship hiring payment requirements"
STIPEND = "stipend eligibility terms"
PARTNER = "partnerships official announcement"
CERT = "certification issuer recognition"
PLACEMENT = "placement guarantee terms"
REVIEWS = "program reviews recruitment advisories"
DETAILS = "internship eligibility duration locations application"
COURSE = "official course catalog enrollment"
ACCESS = "course access tuition audit materials"
CREDENTIAL = "certificate requirements issuer price"
TRAINING = "training internship supervision project requirements"
POLICY = "recruitment fraud fee policy"
ROUTE = "official application process eligibility deadline"
SUBJECTS = {"Scholarship":"scholarship award requirements",
            "Fellowship":"fellowship program funding eligibility",
            "Open-source contributor program":"open source contributors mentors projects",
            "Mentorship program":"mentorship participation requirements",
            "Non-employment program":"official program participation"}
EXA = (*SUBJECTS.values(), ROUTE, ACCESS, CREDENTIAL, TRAINING, POLICY, DETAILS, COURSE, ORG, PROGRAM, COST, GATE, STIPEND, PLACEMENT, CERT)
TAVILY = (*SUBJECTS.values(), ROUTE, ACCESS, CREDENTIAL, TRAINING, POLICY, DETAILS, COURSE, PROGRAM, GATE, ADVISORIES, PARTNER, CERT, PLACEMENT, REVIEWS, STIPEND, COST)


FREE_ACCESS = re.compile(
    r"\b(?:free (?:access to (?:the )?)?(?:course(?: materials?)?|lectures?|learning materials?|access|audit track)(?! (?:certificate|trial|preview|sample))|"
    r"(?:course(?: materials?| content)?|materials?|lectures?|coursework|access|classes?) "
    r"(?:(?:is|are|available|provided|online|completely|entirely|open|to everyone|for|at|accessible|offered|always|publicly) ){0,5}"
    r"(?:free(?:ly available)?|no cost|no charge|without charge)|"
    r"(?:audit|take|access|study|complete|enroll in) (?:this |the )?(?:course|class|materials?) "
    r"(?:for free|at no cost|free of charge|without paying))\b",re.I)
OPTIONAL_CERT = re.compile(
    r"\b(?:optional(?:ly)?|if you (?:choose|want|wish)|if you['’]d like|choose to|can (?:opt|upgrade|purchase)|"
    r"may (?:purchase|upgrade|opt)|choose to (?:purchase|upgrade)|can be purchased|available for an additional fee|not required)\b",re.I)


def profile(text):
    text=field_text(text)
    claims = {}
    for key, pattern in PATTERNS.items():
        for m in re.finditer(pattern, text, re.I | re.M):
            if key in ("fees", "placement", "conditional", "partnerships") and re.search(
                    r"(?i)\b(?:no|never|not|without|avoid|do not pay)\s+(?:\w+\s+){0,2}$",
                    text[max(0,m.start()-35):m.start()]):
                continue
            if key in ("fees","conditional") and re.search(r"(?i)\b(?:waived|not required|none|not applicable)\b", m[0]):
                continue
            claims.setdefault(key, []).append(list(m.span(1 if key == "program" else 0)))
            if len(claims[key]) >= 5:
                break
    # Course identifiers are local claims, never requisition numbers.
    code = re.search(r"(?im)^[ \t]*(?:course|module|class|subject)\s+(?:id|code|number)\s*[:：–-]\s*"
                     r"([a-z]{2,10}[ -]?\d{1,4}[a-z]{0,3})\b", text)
    if not code and re.search(r"(?i)\b(?:course|mooc|syllabus|lecture|curriculum)\b",text):
        code=next((m for m in re.finditer(r"\b([A-Z]{2,8}-?\d{1,3}[a-zA-Z]{0,2})\b",text)
                   if not re.match(r"(?:USD|INR|EUR|GBP)\d",m[1])
                   and not re.search(r"(?i)(?:job|requisition|certificate|position|vacancy) (?:id|code|ref|reference):\s*$",text[max(0,m.start()-32):m.start()])),None)
    if code:
        claims["course_code"]=[list(code.span(1))]
        claims.setdefault("program",[list(code.span(1))])
    if "program" not in claims:
        named = re.search(r"(?i)\b(?:program(?:me)?|course|bootcamp) (?:called |named )?[“\"]([^”\"\r\n]{2,80})[”\"]",text)
        if named:
            claims["program"]=[list(named.span(1))]
    if "program" not in claims:
        # Strip announcement wording, dates and acronyms from a named subject.
        heading=re.search(r"(?im)^[ \t]*(?:subject|opportunity|initiative)\s*[:：]\s*([^\r\n]{3,130})",text)
        if heading:
            name=re.sub(r"(?i)^(?:(?:re|fw|fwd):\s*|applications? (?:open )?for |apply (?:now )?(?:to|for) |announcing |opportunity[: -]+|the )+", "",heading[1].strip())
            name=re.split(r"(?i)\s+(?:[-–—|:]|\(|applications?\b|is (?:now )?open|20\d\d\b)",name)[0].strip()
            if (re.fullmatch(r"[A-Z][\w'’-]*(?: (?:[A-Z][\w'’-]*|of|the|for|in|and)){1,8}",name)
                    and not re.search(r"(?i)\b(?:job|offer|bulletin|newsletter|digest|notice|opportunities|invitation|opening|apply|applications?)\b",name)):
                a=text.index(name,heading.start(1))
                claims["program"]=[[a,a+len(name)]]
    if "program" not in claims:
        # Named initiatives in prose, including lower-case connectors and acronyms.
        named=re.search(r"\b((?:[A-Z][\w'-]* (?:of |the |for |and |in )?){1,6}[A-Z][\w'-]*)"
                        r"(?=\s+(?:\([A-Z][A-Za-z0-9]{1,9}\)|is (?:an? |the )?(?:global |international )?(?:open.source|mentorship|fellowship|scholarship)))",text)
        if named and not re.search(r"(?i)\b(?:dear|regards|hello|bulletin|newsletter|university|department)\b",named[1]):
            claims["program"]=[list(named.span(1))]
    if "program" not in claims:
        names = re.finditer(r"\b([A-Z][\w-]*(?: [A-Z][\w-]*){0,4}) (?:[Ii]nternship|[Pp]rogram|[Cc]ourse)\b|\b([A-Z]{2,8}\d{1,3}[a-z]?)\b",text)
        for named in names:
            start,end=named.span(named.lastindex)
            if named[2] and not re.search(r"(?i)\bcourse\b",text):
                continue
            prefix=re.match(r"(?i)(?:(?:the|a|an|our|your|this|online|free|paid) )+",text[start:end])
            if prefix:
                start+=prefix.end()
            if text[start:end].lower() not in {"a","an","the","no","not","this","our","your","free","paid","online","training","internship","educational","verified"}:
                claims["program"]=[[start,end]]
                break
    for m in DURATION.finditer(text):
        if deadline(text, m) or re.search(
                r"(?i)\b(?:apply|submit|register|respond|enroll|applications? (?:close|due))\s+(?:in|within|by|before)\s*$",
                text[max(0,m.start()-48):m.start()]):
            field = "deadline"
        elif (re.search(r"(?i)hours?|hrs?",m[0]) or
              re.match(r"(?i)\s+(?:of\s+)?(?:experience|prior experience|age|old|ago|notice)\b",text[m.end():])):
            continue
        else:
            field = "duration"
        if len(claims.get(field, [])) < 5:
            claims.setdefault(field, []).append(list(m.span()))
    for limit in re.finditer(r"(?i)\b(?:application deadline|applications? (?:close|due)|apply by|enroll by|registration deadline)"
                             r"\s*(?:is|on|:)?\s*(\d{4}-\d\d?-\d\d?|\d{1,2}\s+[a-z]{3,9}\s+\d{4}|[a-z]{3,9}\s+\d{1,2},?\s+\d{4})\b",text):
        claims.setdefault("deadline",[]).append(list(limit.span(1)))
    pay = economics(text, claims)
    positive = re.sub(r"(?i)\b(?:not|neither|no|isn't|without)\s+(?:(?:an?|paid|formal|job|employment|internships?|or|nor|and|offer|training|course)\b[ ,]*){1,10}", " ", text)
    def has(pattern):
        return bool(re.search(pattern, positive, re.I))
    optional = any(OPTIONAL_CERT.search(s) and re.search(r"(?i)\bcertifi\w*",s)
                   and not re.search(r"(?i)\bnot optional\b",s)
                   for s in re.split(r"[.;\n]",text))
    if optional and not has(r"\b(?:tuition|training fees?|course fees?|enrollment fees?)\b") and "conditional" not in claims:
        claims.pop("fees",None)
    free=FREE_ACCESS.search(text)
    if free and not re.search(r"(?i)\b(?:no|not|never)\s+$",text[max(0,free.start()-12):free.start()]):
        claims["materials"]=[list(free.span())]
    standalone = has(r"\b(?:program(?:me)?|internships?|bootcamp|course|certification|training and|training with)\b")
    training = has(TRAIN) and (standalone or "fees" in claims or not has(WORK))
    intern = any(not negated(text,m.start()) for m in re.finditer(r"(?i)\bintern(?:ships?|s)?\b",text))
    # Explicit scope beats incidental mentions in eligibility, disclaimers and FAQs.
    education = bool(re.search(
        r"(?i)\b(?:education(?:al)?|academic|learning|courses?|mooc|online class|university class)\b",text))
    excludes_work = bool(re.search(
        r"(?i)\b(?:not(?: considered)?|neither|isn['’]t|does not (?:offer|provide|constitute|include))\s+"
        r"(?!(?:only|just|guaranteed)\b)(?:(?:a|an|any|paid|formal|actual|job|recruitment|offer|of|"
        r"employment|placement|opportunity|or|and|nor|for|work|internships?)\b[\s,/-]+){0,9}"
        r"(?:employment|internships?|job offer|job posting|recruitment)\b",text))
    special=next((kind for pattern,kind in (
        (r"\bopen[ -]source\b.{0,65}\b(?:contribut\w*|project\w*|develop\w*|program\w*|mentor\w*)\b","Open-source contributor program"),
        (r"\bscholarships?\b","Scholarship"),(r"\bfellowships?\b","Fellowship"),
        (r"\bmentor(?:ship|ing) (?:program\w*|scheme|initiative)\b","Mentorship program"))
        if has(pattern)),None)
    if (special and not intern and not has(r"\b(?:we are hiring|job title|salary|job offer)\b") and not
            (education and excludes_work and "course_code" in claims)):
        kind=special
        training=True
    elif excludes_work and not education and ("program" in claims or has(r"\b(?:program\w*|initiative|participation)\b")) and not intern:
        kind="Non-employment program"
        training=True
    elif education and excludes_work and "conditional" not in claims and "placement" not in claims:
        kind = "Standalone educational course"
        training = True
        for key in ("compensation","conditional","placement","affiliation"):
            claims.pop(key,None)
        pay.pop("pay",None)
        pay.pop("hourly",None)
    elif has(r"\b(?:campus ambassador|student (?:representative|ambassador))\b"):
        kind = "Campus ambassador or student representative"
        training = True
    elif has(r"\b(?:courses?|mooc)\b") and not intern and not has(WORK) and (optional or "fees" not in claims or "program" in claims or has(r"\btuition\b|^course:|course code|educational course")):
        kind = "Standalone educational course"
        training = True
    elif training and intern and has(r"\b(?:training|bootcamp|course|tuition)\b"):
        kind = "Combined training and internship program"
    elif training and ("fees" in claims or has(r"\bpaid (?:training|course|certification)\b")):
        kind = "Paid training or certification"
    elif has(r"\b(?:on[- ]campus|campus (?:drive|hiring|recruitment|placement)|university recruiting)\b"):
        kind = "Campus recruitment"
    elif intern:
        kind = "Internship"
    elif has(r"\b(?:freelanc\w*|independent contractor|gig work)\b"):
        kind = "Freelance opportunity"
    elif training:
        kind = "Unclear or ambiguous opportunity"
    elif pay.get("pay") or has(WORK + r"|\b(?:position|role|offer letter|job title|employer|we offer you)\b"):
        kind = "Employment offer"
    else:
        kind = "Unclear or ambiguous opportunity"
    if kind=="Scholarship" and re.search(r"(?i)covers tuition",text) and not re.search(r"(?i)\b(?:fees?|deposit|payment)\b",text):
        claims.pop("fees",None)
    return dict(kind=kind, optional_certificate=optional, claims=claims, economics=pay,
                certification=has(r"\b(?:certificates?|certifications?|certified|accreditation)\b"), program=bool(intern or training or "placement" in claims))


def topics(info):
    if not info["program"]:
        return ORG, ADVISORIES
    claims = info["claims"]
    if info["kind"] in SUBJECTS:
        return SUBJECTS[info["kind"]], ROUTE
    if info["kind"]=="Standalone educational course":
        return COURSE, PARTNER if "partnerships" in claims else CREDENTIAL if info["certification"] else ACCESS
    priorities = []
    if "conditional" in claims:
        priorities.append(GATE)
    if "fees" in claims or "refund" in claims:
        priorities.append(COST)
    if "placement" in claims:
        priorities.append(PLACEMENT)
    if "compensation" in claims:
        priorities.append(STIPEND)
    if info["certification"]:
        priorities.append(CERT)
    primary = next(iter(priorities), PROGRAM)
    secondary = DETAILS if info["kind"]=="Internship" else REVIEWS
    independent = PARTNER if "partnerships" in claims else next(iter(priorities[1:]), secondary)
    return primary, independent


def objectives(info):
    keys = ["employer","registry","sender"]
    if info["kind"] in SUBJECTS:
        return ["employer","program","channel"]+[k for k in ("duration","eligibility","region","fees","compensation") if k in info["claims"]]
    if info["kind"] == "Standalone educational course":
        keys = ["employer","program","channel"]
        for key in ("duration","fees","eligibility","partnerships","materials","issuer","conditions","region"):
            if key in info["claims"]:
                keys.append(key)
        return keys + (["certification"] if info["certification"] else [])
    if info["program"]:
        keys.extend(["program","channel"])
        combined=info["kind"]=="Combined training and internship program"
        if combined:
            keys.append("internship_terms")
        if "fees" in info["claims"] or "training" in info["kind"].lower():
            keys.append("fees")
        if "refund" in info["claims"] or combined:
            keys.append("refund")
        if "conditional" in info["claims"] or combined:
            keys.append("conditional")
        if "region" in info["claims"]:
            keys.append("region")
        if "duration" in info["claims"]:
            keys.append("duration")
    else:
        keys.append("vacancy")
    for key in ("compensation","eligibility","partnerships","placement","affiliation","recruiter"):
        if key in info["claims"]:
            keys.append(key)
    if info["certification"]:
        keys.append("certification")
        if "issuer" in info["claims"]:
            keys.append("issuer")
    if info["program"] and "compensation" in keys and "eligibility" not in keys:
        keys.append("eligibility")
    return keys


def followup_topics(info):
    """Same fixed topics for consent and scheduling, in order of consequence."""
    wanted=set(objectives(info))
    if info["kind"] in SUBJECTS:
        choices=[(ROUTE,("channel","eligibility")), (PROGRAM,("program","duration","region")), (COST,("fees",))]
    elif info["kind"]=="Standalone educational course":
        choices=[(ACCESS,("materials","fees")), (CREDENTIAL,("certification","issuer","conditions")),
                 (COURSE,("program","channel","eligibility","duration","region"))]
    elif info["program"]:
        choices=[(GATE,("conditional",)), (COST,("fees","refund")),
                 (TRAINING,("internship_terms",)), (STIPEND,("compensation",)),
                 (DETAILS,("duration","eligibility","channel","region")),
                 (CERT,("certification","issuer")), (PLACEMENT,("placement",)), (PROGRAM,("program",))]
    else:
        choices=[]
    return [(topic,tuple(key for key in keys if key in wanted))
            for topic,keys in choices if wanted.intersection(keys)]
