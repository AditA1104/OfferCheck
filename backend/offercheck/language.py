"""Local-only temporal and pay normalization. Spans always index the original message."""
import re

PERIOD = r"(?:(?:a|an|each|per|every|/)\s*(?:hour|day|week|month|year)|hourly|daily|weekly|monthly|annually|yearly)"
MONEY = re.compile(r"(?<!\w)(USD|INR|EUR|GBP|CAD|AUD|US\$|[$₹£€])\s*([0-9][0-9,]{0,11}(?:\.\d{1,2})?)"
                   r"(?![\d,]\d)\s*(?:" + "(" + PERIOD + r")\b)?", re.I)
HOURS = re.compile(r"\b(\d{1,3})(?:\s*(?:[-–—]|to)\s*(\d{1,3}))?[ -]*(?:hours?|hrs?)\b"
                   r"(?:\s*(" + PERIOD + r")\b)?", re.I)
VAGUE = (r"\b(?:(?:miscellaneous|various|small|unspecified|simple|light|basic|odd|general|little|routine) "
         r"(?:online |daily |administrative |office |remote )?(?:tasks?|duties|errands|assignments?|work|chores)|"
         r"(?:tasks?|duties|details|responsibilities|assignments?) (?:will be |are |to be )?"
         r"(?:discussed|shared|assigned|provided|explained|disclosed|revealed) (?:later|after\b|upon\b)|"
         r"help (?:me |us )?(?:with )?(?:whatever|anything|as needed))\b")
CHANNEL = (r"\b(?:write|use|switch|communicate|respond|reach|contact|reply|send|move|continue|email|correspond|"
           r"provide|share|forward|text)\b[^.;\n]{0,65}\b(?:(?:your|my|a) )?"
           r"(?:personal|private|non[- ](?:school|campus|university|work)|outside) "
           r"(?:e-?mail|mailbox|inbox|chat|address|account)\b")
UNSOLICITED = (r"\b(?:unsolicited|without (?:applying|an application)|randomly (?:chosen|selected)|"
               r"(?:found|obtained|got|selected|picked|sourced) [^.\n]{0,48}(?:directory|mailing list|database)|"
               r"no application (?:is )?(?:needed|required))\b")
AFFILIATION = (r"\b(?:on behalf of|affiliated with|approved by|representing|referred by|endorsed by|"
               r"from (?:the |your )?(?:university|college|campus|student|career services))\b[^.;\n]{0,55}")
NEGATION = r"\b(?:never|not|avoid|do not|don't|beware|scammers?|fraudsters?|refuse|won't|without payment)\b"

def period(value):
    value = (value or "").lower()
    return next((p for p in ("hour","day","week","month","year") if p in value),
                "day" if "daily" in value else "year" if "annual" in value else None)


def deadline(text, m):
    left = re.split(r"[.;!?\n]", text[max(0,m.start()-60):m.start()])[-1]
    right = text[m.end():m.end()+32]
    return bool(re.search(r"(?i)\b(?:within|deadline|respond in|reply in|pay in|no later than|expires? in|"
                          r"time limit|only have|next)\s*[:–-]?\s*$", left) or
                re.match(r"(?i)\s*(?:(?:payment |reply |response |application )?deadline|response window|notice|to (?:pay|reply|respond|apply|accept|confirm))\b",right)
                or re.search(r"(?i)\b(?:payment|application|response|reply) (?:due|window|deadline)(?: in)?\W*$",left))


def economics(text, claims):
    amounts, loads = [], []
    for m in MONEY.finditer(text):
        left = re.split(r"[.;!?\n]",text[max(0,m.start()-55):m.start()])[-1]
        if re.search(r"(?i)\b(?:fees?|pay (?:us|a)|tuition|deposit|cost|transfer|send|refund|(?<!weekly )payment)\b",left):
            continue
        freq = period(m[3])
        if not freq:
            suffix = re.match(r"(?i)\s*(?:USD|INR)?\s*(?:paid |payable |on a )?(weekly|monthly|hourly|daily)\b",text[m.end():])
            freq = period(suffix[1]) if suffix else None
        prefix = re.search(r"(?i)\b(weekly|daily|monthly|hourly|annual)\s*(?:base |gross )?(?:salary|pay|stipend|compensation|payment|wage|income|earnings)?\s*(?:of|is|will be|at)?\W*$",left)
        if not freq and prefix:
            freq = period(prefix[1])
        if not freq:
            qualifier=re.search(r"(?i)\b(?:salary|pay|compensation|stipend)\s*\((weekly|monthly|hourly|daily)\)\W*$",left)
            if qualifier:
                freq=period(qualifier[1])
        if not freq and not re.search(r"(?i)\b(?:earn|salary|pay|stipend|compensation|paid|wage|make|income)\b",left):
            continue
        if not re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?",m[2]):
            continue
        currency = {"US$":"USD","₹":"INR","€":"EUR","£":"GBP"}.get(m[1].upper(),m[1].upper())
        if currency=="$" and re.match(r"(?i)\s*USD\b",text[m.end():]):
            currency="USD"
        amounts.append(dict(amount=float(m[2].replace(",","")), currency=currency, frequency=freq,
                            span=list(m.span())))
    for m in HOURS.finditer(text):
        if deadline(text,m):
            continue
        low,high = int(m[1]),int(m[2] or m[1])
        if not 0 < low <= high <= 168:
            continue
        freq = period(m[3])
        # Inherit only from an explicitly linked offer, not another sentence.
        if not freq and len(amounts)==1:
            pay = amounts[0]
            if re.fullmatch(r"(?i)\s*(?:for|working|for working)\s+(?:(?:only|just|about|around)\s+)?",
                            text[pay["span"][1]:m.start()]):
                freq=pay["frequency"]
        loads.append(dict(min_hours=low,max_hours=high,frequency=freq,span=list(m.span())))
    data = {}
    if len(loads)==1:
        data["workload"]=loads[0]
        claims["workload"]=[loads[0]["span"]]
    if len(amounts)==1:
        pay=amounts[0]
        data["pay"]=pay
        claims["compensation"]=[pay["span"]]
        if pay["frequency"]=="hour":
            data["hourly"]=[pay["amount"]]*2
        elif len(loads)==1 and pay["frequency"] and pay["frequency"]==loads[0]["frequency"]:
            data["hourly"]=[round(pay["amount"]/loads[0][key],2) for key in ("max_hours","min_hours")]
    return data


def suggestion_matches(kind, quote):
    patterns = {
        "credentials": r"\b(?:send|share|supply|provide|enter|submit|forward|give|upload|disclose)\b.{0,50}\b(?:otp|password|pin|passcode|verification code|login code|one.time code|bank details|passport)\b",
        "pressure": r"\b(?:urgently|immediately|act now|right away|within \d+ (?:minutes|hours))\b",
        "payment": r"\b(?:fees?|tuition|deposit|payment required|remit|pay us|wire funds|send funds)\b",
        "off_channel": r"\b(?:forms?|forms\.gle|personal (?:chat|email|e-mail|account)|private inbox|external portal|messenger|telegram|whatsapp)\b|" + CHANNEL,
        "vague_role": VAGUE + r"|\b(?:assorted|varied|diverse|random|different|a few|some) (?:small |basic )?(?:tasks?|duties|responsibilities|errands|assignments?)\b",
        "promise": r"\b(?:promise|assure|guarantee)\b.{0,35}\b(?:job|employment|placement)\b|\b(?:high|easy|excellent) (?:pay|income)\b",
    }
    return bool(re.search(patterns[kind],quote,re.I) or (kind=="promise" and MONEY.search(quote)))
