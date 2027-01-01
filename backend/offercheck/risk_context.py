"""Contextual evidence for deterministic rules. Never fetch or export incoming links."""
import re

# Unicode and line wrapping may separate the request, item and condition.
COST = re.compile(
    r"\b(?:(?:fully |partially )?(?:non[ -]?)?refundable[ -]|(?:application|recruitment|registration|"
    r"training|security|equipment|on[ -]?boarding|background|verification|administrative|joining|"
    r"processing|refundable|reservation|documentation|one[ -]time|upfront|advance|kit|uniform|"
    r"laptop|hiring|induction|interview|placement|assessment|enrollment|employment|job|offer)[ -]){0,6}"
    r"(?:fees?|charges?|deposit|payments?|bond|purchase|amount)\b",re.I)
DEMAND = re.compile(r"\b(?:must|mandatory|compulsory|required|necessary|prerequisite|payable|due|"
                    r"remit|transfer|wire|submit|send|pay|settle|purchase|buy|deposit into|need to|"
                    r"condition of|only after|before (?:we|you)|to (?:confirm|secure|activate|release|reserve))\b",re.I)
AMOUNT = re.compile(r"(?:\b(?:INR|USD|GBP|EUR|Rs)|[₹$£€])\s*[\d,]+|\b[\d,]+\s*(?:INR|USD|GBP|EUR)\b",re.I)
HIRING = re.compile(r"\b(?:recruitment|hiring|employment|on[ -]?boarding|joining|placement|job|interview|"
                    r"appointment letter|offer letter|work equipment|start work|internship|position)\b",re.I)
PURCHASE = re.compile(r"\b(?:buy|purchase|pay for|enroll in|complete paid)\b.{0,55}\b(?:training|"
                      r"certification|course|equipment|laptop|starter kit|software|uniform)\b",re.I)
SENSITIVE = re.compile(r"\b(?:bank(?:ing)? (?:account|verification|details|information|particulars|proof)|"
                       r"government[ -]issued (?:id|identification)|identity (?:proof|verification|document|card)|"
                       r"proof of identity|passport (?:copy|scan)|voided check|routing number|tax identification)\b",re.I)
NEGATIVE = re.compile(r"\b(?:not|no|never|without|avoid|refuse|waived|optional|do not|don['’]t|"
                      r"won['’]t|scammers?|beware|prohibited|no longer|already paid)\b",re.I)


def context_spans(text):
    # Keep character indices aligned with the original, including OCR punctuation.
    normalized=text.translate(str.maketrans("‐‑‒–—\u00a0","----- "))
    # Join only continuations of a fee label, preserving one character per offset.
    normalized=re.sub(r"(?i)(?<=\brs)\.(?=\s*\d)", " ",normalized)
    normalized=re.sub(r"(?i)(?<=\bfee)\n(?=\s*(?:of|is|INR|USD|[₹$]))"," ",normalized)
    for block in re.finditer(r"(?:[^!?;\n.]|\.(?=\d))+",normalized):
        if len(block[0])>600:
            continue
        for part in re.finditer(r"(?i)(?:^|\b(?:but|however|instead)\b)(.+?)(?=\b(?:but|however|instead)\b|$)",block[0]):
            clause=part[1].strip()
            if not clause or NEGATIVE.search(clause):
                continue
            start=block.start()+part.start(1)+len(part[1])-len(part[1].lstrip())
            end=start+len(clause)
            cost=COST.search(clause)
            purchase=PURCHASE.search(clause)
            candidate=cost or purchase
            if candidate and not re.search(
                    r"(?i)\b(?:direct deposit|salary|stipend|compensation|payroll|payment receipt|"
                    r"invoice|payment history|payment confirmation|proof of payment|payment verification code|"
                    r"reimbursed expenses|employer pays|we (?:will )?(?:pay|cover)|(?:paid|covered|borne) by (?:us|the company|the employer))\b",clause):
                academic=re.search(r"(?i)\b(?:tuition|course|class|workshop|education|certificate|certification|"
                                   r"training|bootcamp|enrollment|semester)\b",clause)
                specific=re.search(r"(?i)\b(?:recruitment|registration|security|equipment|onboarding|processing|"
                                   r"refundable|joining|verification|application|interview|hiring)\b",candidate[0])
                if cost and re.search(r"(?i)\b(?:deposit|charge)\b.{0,35}\bfor (?:your |the )?(?:equipment|onboarding|registration|hiring)\b",clause):
                    specific=True
                gate=re.search(r"(?i)\b(?:before|after|condition|to secure|to start|to get|to receive|to qualify|"
                               r"for (?:the |this |your )?(?:internship|job|role|employment)|prerequisite|contingent|requires?|mandatory)\b",clause)
                # Tuition alone and reimbursement of legitimate costs do not establish a hiring demand.
                tied=HIRING.search(clause) and (gate or purchase)
                clear_cost=cost and (specific or (tied and "purchase" in cost[0].lower()) or re.search(r"(?i)\b(?:fee|charge|deposit|bond)s?\b",cost[0]))
                if ((not academic or tied) and
                    ((clear_cost and DEMAND.search(clause) and (specific or tied or HIRING.search(clause)))
                     or (specific and AMOUNT.search(clause) and (HIRING.search(clause) or
                         re.search(r"(?i)\b(?:refundable|non[ -]?refundable|equipment|onboarding|security)\b",clause)))
                     or (purchase and tied and DEMAND.search(clause)))):
                    yield start,end,"Upfront fee request"
            if (SENSITIVE.search(clause) and re.search(
                    r"(?i)\b(?:furnish|forward|submit|send|share|upload|supply|attach|provide|requested|"
                    r"must|mandatory|required|needed|verify|complete|confirm|collect|disclose)\b",clause)
                    and re.search(r"(?i)\b(?:before (?:your |an? |the )?(?:offer|interview|selection|hiring|joining)|"
                                  r"immediately|by email|reply with|whatsapp|telegram|to secure|to release)\b",clause)):
                yield start,end,"Sensitive document or banking request"


DOCUMENTS = {
    "Aadhaar": r"\baadha+a?r(?: card)?\b",
    "PAN": r"\bPAN(?: card| number| details)?\b",
    "Bank information": r"\bbank(?:ing)?(?: account)? (?:details|information|number|particulars|proof|verification)\b|\bIFSC\b",
}


def requested_documents(text):
    """Bind document labels to a request in the same clause or short list."""
    found={}
    for match in re.finditer(r"[^.!?;\n]+",text):
        clause=match[0]
        prefix=text[max(0,match.start()-150):match.start()]
        heading=re.search(r"(?im)^[^\n.!?;]{0,90}(?:required documents|documents required|submit|provide|share|send|upload|attach|verification documents)[^.\n!?;]{0,55}:\s*\n(?:[ \t]*[-*•\d)]{1,3}[^\n]{1,48}\n){0,4}$",prefix)
        context=(heading[0] if heading else "")+clause
        if (NEGATIVE.search(context) or re.search(r"(?i)\b(?:after (?:joining|hire|acceptance)|payroll|direct deposit|secure portal|employee portal|post.hire)\b",context)
                or not (heading or re.search(r"(?i)\b(?:provide|submit|share|send|email|upload|attach|furnish|supply|required|mandatory|needed|requested|reply with|forward)\b",clause))):
            continue
        for label,pattern in DOCUMENTS.items():
            token=re.search(pattern,clause,re.I)
            if token and (label!="PAN" or token[0].startswith("PAN") or " " in token[0]):
                found.setdefault(label,[match.start()+token.start(),match.start()+token.end()])
    return found
