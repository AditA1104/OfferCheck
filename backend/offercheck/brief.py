"""User-facing synthesis of scored rules and supported claims. No new scoring."""
LABELS = {
    "payment":"Payment requested before work", "identity":"Identity or banking data requested",
    "credentials":"Access codes or passwords requested", "lookalike":"Sender resembles the employer’s domain",
    "channel":"Unverified communication or application route", "personal_mail":"Personal sender mailbox",
    "selection":"Screening appears to be skipped", "unsolicited":"Unexpected recruitment contact",
    "reward":"Unusually high pay in context", "vague":"Responsibilities are unclear",
    "pressure":"Pressure to act quickly", "paid_placement":"Payment tied to a placement promise",
    "listing_conflict":"Job reference points to a different role",
}
FACTS = {
    "program":"Organizer describes this program", "channel":"Published application route found",
    "employer":"Organization identity supported", "registry":"Active legal entity found",
    "vacancy":"Matching listing found", "duration":"Duration matches", "eligibility":"Eligibility matches",
    "certification":"Certificate terms supported", "materials":"Free course access supported",
    "compensation":"Published compensation matches", "internship_terms":"Internship conditions published",
    "region":"Location matches", "fees":"Published cost information found",
}


def summarize(result, info, sender, historical):
    evidence=result["evidence"]
    gaps=set(result["unresolved"])
    supported=set(result["objectives"])-gaps
    conflicts={i["check"] for i in evidence if i["state"]=="contradicted"}
    risks={i["rule"]:i for i in evidence if i["points"]}
    course=info["kind"]=="Standalone educational course"
    program=info["program"]
    action="Check the organization’s published contact details before responding."
    if "payment" in risks:
        action="Stop before paying. Confirm the fee policy directly with the employer using a separately sourced contact."
        if "identity" in risks or "credentials" in risks:
            action="Do not pay or send documents, banking details or codes. Contact the employer independently."
    elif "credentials" in risks or "identity" in risks:
        action="Withhold credentials and documents. Verify the request using an independently located official contact."
    elif risks.keys() & {"channel","lookalike","personal_mail"}:
        action="Pause the conversation. Find the organization’s official site independently and confirm the recruiter there."
    elif "paid_placement" in risks or "conditional" in gaps:
        action="Get the total price, refund policy and internship requirements in writing before enrolling."
    elif conflicts:
        action="Resolve the conflicting claim with its original publisher before proceeding."
    elif historical:
        action="Ask for an archived listing or confirmation for the original date."
    elif course:
        action="Use the institution’s course catalog. Check which materials and credentials require payment."
    elif info["kind"]=="Open-source contributor program":
        action="Check the organizer’s project list, contributor guidelines and proposal deadline before applying."
    elif info["kind"]=="Scholarship":
        action="Confirm the award amount, eligibility and deadline with the institution’s financial aid office."
    elif info["kind"]=="Fellowship":
        action="Check funding, time commitment and eligibility in the current fellowship announcement."
    elif info["kind"]=="Mentorship program":
        action="Confirm the mentor list, participation requirements and dates on the organizer’s website."
    elif "reward" in risks or "compensation" in gaps:
        action="Confirm the pay period, hours and responsibilities through the organization’s published contact."
    elif program:
        action=("Use the published route and check current dates. Verify any direct invitation separately."
                if "channel" in supported else "Find the current application route on the organizer’s own website.")
    elif "vacancy" in gaps:
        action="Ask for the exact role and requisition number, then compare them with the employer’s careers site."

    def dimension(label, description, state="unverified"):
        return dict(label=label,description=description,state=state)

    def claim(label, keys, positive):
        if keys & conflicts:
            return dimension(label,"Conflicting evidence","contradicted")
        if keys & supported:
            return dimension(label,positive,"supported")
        return dimension(label,"Not established")

    dimensions=[
        claim("Institution" if course else "Organization",{"employer","registry"},"Identity supported"),
        claim("Course" if course else "Program" if program else "Vacancy",
              {"program"} if program else {"vacancy"},"Published offering found"),
    ]
    if risks.keys() & {"lookalike","personal_mail"}:
        dimensions.append(dimension("Sender","Domain concern","suspicious"))
    elif sender:
        dimensions.append(dimension("Sender","Domain matches only" if "sender" in supported else "Recruiter unverified"))
    else:
        dimensions.append(dimension("Sender","Not supplied","neutral"))
    route="Enrollment" if course else "Application"
    if "channel" in risks:
        dimensions.append(dimension(route,"Channel concern","suspicious"))
    elif program:
        dimensions.append(claim(route,{"channel"},"Published route found"))
    else:
        dimensions.append(dimension(route,"Not checked separately","neutral"))
    sensitive=risks.keys() & {"payment","credentials","identity","paid_placement"}
    dimensions.append(dimension("Money & data","Request flagged","suspicious") if sensitive else
                      dimension("Money & data","Terms unresolved" if {"fees","conditional"} & gaps else
                                "No risky request detected","unverified" if {"fees","conditional"} & gaps else "neutral"))

    key_findings=[]
    for rule,label in LABELS.items():
        if rule in risks:
            if rule=="identity" and risks[rule].get("documents"):
                label="Requested documents · "+", ".join(risks[rule]["documents"])
            if rule=="payment" and risks[rule].get("fee_type"):
                label=risks[rule]["fee_type"]+" requested before work"
            key_findings.append(dict(id=risks[rule]["id"],state="suspicious",text=label))
    for key in sorted(conflicts):
        source=next(i for i in evidence if i["check"]==key and i["state"]=="contradicted")
        key_findings.append(dict(id=source["id"],state="contradicted",text="Conflict · "+key.replace("_"," ")))
    for key,label in FACTS.items():
        if key in supported:
            if key=="registry" and "employer" in supported:
                continue
            source=next(i for i in evidence if i["check"]==key and i["state"]=="supported")
            key_findings.append(dict(id=source["id"],state="supported",text=label))
    for key in sorted(gaps):
        if len(key_findings)>=4:
            break
        if key=="registry" and "employer" in supported:
            continue
        key_findings.append(dict(state="unverified",check=key))
    if not risks and not conflicts and "program" in supported and "channel" in supported and not sender:
        result["headline"]=("Course and enrollment information supported" if course else
                            "Program and application route supported")
    if risks and not conflicts:
        result["summary"]=("The message contains requests that could expose money or sensitive information."
                           if sensitive else "The message contains warning signs that warrant independent verification.") + (
                               " A published program cannot authenticate this invitation." if "program" in supported else "")
    if info["kind"] in {"Scholarship","Open-source contributor program","Fellowship","Mentorship program"}:
        result["advice"]=action+" Verify any stated funding, selection conditions and dates with the organizer."
    return dict(immediate=action,dimensions=dimensions,key_findings=key_findings[:4])
