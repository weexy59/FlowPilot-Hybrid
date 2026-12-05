import re
from datetime import date
from math import isfinite

from ..ml.local_models import prediction
from ..ml.text_data import CATEGORIES
from .workflow_schema import validate

ALIASES = {
    "leave": r"\bleaves?\b|\babsence\b|\bsick days\b",
    "admission": r"\badmissions?\b|\benrol+l?ment\b|student registration|new students?|academic transcripts? for",
    "event": r"\bevent\b|\bhackathon\b|\bwaitlist\b|\bseminar\b|workshop registration|reserve seats|\bconference\b",
    "purchase": r"\bpurchas\w*\b|\bprocurement\b|\bvendor quote\b|\bbuy\b",
    "club": r"\bclubs?\b|\bsociety\b|\bmembership\b",
    "scholarship": r"\bscholarships?\b|\bbursar(?:y|ies)\b|\btuition assistance\b|financial aid",
    "internship": r"\binternships?\b|\bplacement\b|work experience",
    "equipment": r"\bequipment\b|\bborrow\b|\bcheckout\b|laptop loan|lab tools",
    "grievance": r"\bgrievances?\b|\bcomplaints?\b|\bdispute\b",
    "document": r"document verification|verify .{0,25}(?:documents?|certificates?|transcripts?)|certificate verification",
    "general": r"general approval|generic approval|manager sign.off|routine internal request",
    "custom": r"\bcustom\b|\bbespoke\b|\btailored\b",
}
INTENT_PATTERNS = {
    "modify": r"^\W*(modify|edit|change|update|replace|remove)\b|(?:existing|current) workflow",
    "optimize": r"\boptimi[sz]\w+\b|\bbottlenecks?\b|\bsimplify\b",
    "analytics": r"how many|\bcount\b|\banalytics\b|\btrends\b|most pending",
    "retrieve": r"\b(which|list|show|find|retrieve)\b",
    "analyze": r"\b(analy[sz]e|assess|predict|detect)\b|why.*priority",
    "create": r"\b(create|build|generate|design|set up|make|automate)\b",
}
WORDS = dict(one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10,
             twenty=20, fifty=50, hundred=100)
NUMBER = r"(\d[\d,]*(?:\.\d+)?|" + "|".join(WORDS) + r")(?!\w)"
UNSUPPORTED = re.compile(r"\b(webhook|javascript|python|sql|spreadsheet sync|send (?:an? )?(?:sms|email)|whatsapp|loop indefinitely|parallel approvals?|external api)\b", re.I)


def normalize(text):
    return text.casefold().strip()


def infer(text, threshold=.70):
    value = normalize(text)
    category = prediction("workflow_category", value)
    intent = prediction("workflow_intent", value)
    matched = [key for key, pattern in ALIASES.items() if re.search(pattern, value)]
    if "purchase" in matched and "equipment" in matched:
        matched.remove("equipment")
    if "admission" in matched and "document" in matched:
        matched.remove("document")
    if len(matched) > 1 and "general" in matched:
        matched.remove("general")
    if len(matched) > 1 and "custom" in matched:
        matched.remove("custom")
    rule_intent = next((key for key, pattern in INTENT_PATTERNS.items() if re.search(pattern, value)), None)
    if len(matched) == 1:
        selected, basis = matched[0], "explicit_terms"
    elif not matched and category and category["confidence"] >= threshold:
        selected, basis = category["label"], "model"
    else:
        selected, basis = None, "clarification"
    return dict(category=selected, category_name=CATEGORIES[selected][0] if selected else None,
                matched_categories=matched, basis=basis, category_prediction=category, intent_prediction=intent,
                intent=rule_intent or (intent["label"] if intent and intent["confidence"] >= threshold else "assistance"),
                confidence=category["confidence"] if category and selected == category["label"] else None,
                model_version=category["model_version"] if category else None)


def field(key, label, kind="text", required=True, **config):
    return dict(name=key, label=label, type=kind, required=required, **config)


NAME = field("name", "Full name")
STUDENT = field("student_name", "Student name")
USN = field("usn", "USN")
EMAIL = field("email", "Email", "email")
DEPT = field("department", "Department")
SEM = field("semester", "Semester", "number", min=1, max=12)
START = field("start_date", "Start date", "date")
END = field("end_date", "End date", "date")
REASON = field("reason", "Reason", "textarea")
DOCUMENT = field("document", "Supporting document", "file")
MARKS = field("marks", "Marks percentage", "number", min=0, max=100)

FIELDS = {
    "leave": [STUDENT, USN, DEPT, SEM, field("section", "Section"), EMAIL,
              field("leave_type", "Leave type", "select", options=["Medical", "Personal", "Academic", "Other"]),
              START, END, REASON, field("supporting_document", "Supporting document", "file", False)],
    "event": [field("name", "Participant name"), USN, EMAIL, field("phone", "Phone"), DEPT, SEM,
              field("event", "Event", "select", options=["Main event"]), field("event_date", "Event date", "date", False)],
    "admission": [NAME, EMAIL, field("phone", "Phone"), field("academic_details", "Academic details", "textarea"),
                  field("qualification", "Previous qualification"), MARKS, field("course", "Course"), DOCUMENT],
    "purchase": [field("name", "Requester name"), DEPT, field("item", "Item"),
                 field("quantity", "Quantity", "number", min=1), field("cost", "Unit cost", "number", min=0),
                 field("reason", "Justification", "textarea"), field("vendor", "Vendor"),
                 field("quotation", "Supporting quotation", "file", False)],
    "club": [STUDENT, USN, DEPT, SEM, field("club", "Club", "select", options=["Robotics", "Debate", "Photography"]),
             field("interests", "Interests", "textarea"), field("experience", "Experience", "textarea", False),
             field("reason", "Motivation", "textarea")],
    "scholarship": [STUDENT, USN, EMAIL, MARKS, field("program", "Scholarship program"), DOCUMENT, REASON],
    "internship": [STUDENT, USN, EMAIL, SEM, field("position", "Internship position"), field("resume", "Resume", "file"), REASON],
    "equipment": [NAME, DEPT, field("equipment", "Equipment"), START, END, REASON],
    "grievance": [NAME, EMAIL, DEPT, field("subject", "Grievance subject"), REASON, {**DOCUMENT, "required": False}],
    "document": [NAME, EMAIL, field("document_type", "Document type"), DOCUMENT],
    "general": [NAME, EMAIL, REASON],
    "custom": [NAME, EMAIL, REASON],
}

ALIASED_FIELDS = {
    "full_name": "name", "participant_name": "name", "requester_name": "name", "email_address": "email",
    "student_id": "usn", "unit_cost": "cost", "total_cost": "cost", "amount": "cost",
    "previous_qualification": "qualification", "supporting_documents": "supporting_document",
    "leave_reason": "reason", "justification": "reason", "motivation": "reason",
    "marks_percentage": "marks", "event_selection": "event", "phone_number": "phone",
    "course_selection": "course", "club_selection": "club",
}


def extracted_number(text, patterns, default=None, maximum=1e9):
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            raw = match.group(1).casefold()
            value = float(WORDS[raw] if raw in WORDS else raw.replace(",", ""))
            return value if isfinite(value) and 0 <= value <= maximum else default
    return default


def key_of(label):
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:70]


def additional_fields(text, fields):
    match = re.search(r"(?:fields\s*:\s*|(?:collect|capture|ask for|include fields for)\s+)([^.;\n]{2,400})", text, re.I)
    if not match:
        return
    known = {item["name"]: item for item in fields}
    for raw in re.split(r",|\band\b", match[1], flags=re.I)[:15]:
        raw = re.split(r"\b(?:then|before|when|with a capacity|and route)\b", raw.strip(), maxsplit=1, flags=re.I)[0].strip()
        typed = re.fullmatch(r"(optional |required )?([\w -]{2,48}?)(?:\s*\((text|number|email|date|file|textarea|checkbox)\))?", raw, re.I)
        if not typed:
            continue
        qualifier, label, kind = typed.groups()
        key = ALIASED_FIELDS.get(key_of(label), key_of(label))
        if key == "name" and "student_name" in known:
            key = "student_name"
        if key == "duration" and {"start_date", "end_date"} <= known.keys():
            continue
        if key in known:
            if qualifier:
                known[key]["required"] = qualifier.strip().lower() == "required"
        elif key and key[0].isalpha():
            guessed = "date" if key.endswith("date") else "email" if "email" in key else "file" if any(item in key for item in ("document", "attachment", "receipt")) else "text"
            fields.append(field(key, label.strip().capitalize(), kind or guessed, (qualifier or "").strip().casefold() != "optional"))
            known[key] = fields[-1]


def requirements(text, category):
    value = normalize(text)
    fields = [{**item} for item in FIELDS[category]]
    additional_fields(text, fields)
    policy = dict(category=category)
    thresholds = {
        "leave": ([r"(?:longer than|over|exceed(?:s|ing)?|more than|up to)\s+" + NUMBER + r"\s+(?:calendar )?days?",
                   r"\b(?:hod\s+)?threshold\s*(?:of|=|:)?\s*" + NUMBER], 3),
        "purchase": ([r"(?:over|above|exceed(?:s|ing)?|more than|threshold(?: of)?)\s*(?:rs\.?\s*|[$₹€]\s*)?" + NUMBER], 50000),
    }
    if category in thresholds:
        patterns, default = thresholds[category]
        policy["escalation_threshold"] = extracted_number(value, patterns, default)
    minimum_marks = extracted_number(value, [r"(?:marks(?: of)?|minimum marks(?: of)?|at least|minimum of)\s*" + NUMBER + r"\s*(?:%|percent)"], 50 if category in ("admission", "scholarship") else None, 100)
    minimum_semester = extracted_number(value, [r"(?:minimum (?:of )?semester|semester(?:s)? (?:at least|from))\s*" + NUMBER],
                                         1 if category in ("event", "club", "internship") else None, 12)
    if minimum_marks is not None and any(item["name"] == "marks" for item in fields):
        policy["minimum_marks"] = minimum_marks
    if minimum_semester and any(item["name"] == "semester" for item in fields):
        policy["minimum_semester"] = int(minimum_semester)
    deadline = re.search(r"(?:deadline|close date)\s*(?:is|on|:|=)?\s*(\d{4}-\d{2}-\d{2})", value)
    if deadline:
        try:
            policy["deadline"] = date.fromisoformat(deadline.group(1)).isoformat()
        except ValueError:
            pass
    duplicates = {
        "leave": ["usn", "start_date", "end_date"], "event": ["usn", "event"],
        "admission": ["email", "course"], "purchase": ["item", "cost", "quantity", "vendor"],
        "club": ["usn", "club"], "scholarship": ["usn", "program"], "internship": ["usn", "position"],
        "equipment": ["equipment", "start_date", "end_date"], "grievance": ["email", "subject"],
    }
    policy["duplicate_fields"] = duplicates.get(category, [])
    if category == "event":
        capacity = extracted_number(value, [r"(?:capacity(?: of| is)?|limit(?: to)?|maximum of)\s*" + NUMBER,
                                            NUMBER + r"\s+(?:seats|participants|places)"], 50, 100000)
        policy["capacity"] = max(1, int(capacity))
        choices = re.search(r"(?:event options|events?)\s*:\s*([^.;\n]{2,120})", text, re.I)
        if choices:
            options = list(dict.fromkeys(item.strip() for item in re.split(r",|\band\b", choices.group(1)) if item.strip()))
            if options:
                next(item for item in fields if item["name"] == "event")["options"] = options[:10]
        if re.search(r"\bteams?\b", value):
            fields.append(field("team_details", "Team details", "textarea", "optional team" not in value))
    if category == "club":
        choices = re.search(r"club options\s*:\s*([^.;\n]{2,100})", text, re.I)
        if choices:
            options = list(dict.fromkeys(item.strip() for item in choices.group(1).split(",") if item.strip()))
            if options:
                next(item for item in fields if item["name"] == "club")["options"] = options
    if category in ("event", "club", "admission"):
        selection = {"event":"event", "club":"club", "admission":"course"}[category]
        selector = next(item for item in fields if item["name"] == selection)
        rules = {}
        for option in selector.get("options", []):
            prefix = r"\b" + re.escape(option) + r"\s+(?:requires?|allows?|has|limits? to)\s+"
            minimum = extracted_number(value, [prefix + r"(?:at least\s+)?semester\s+" + NUMBER], maximum=12)
            seats = extracted_number(value, [prefix + NUMBER + r"\s+seats"], maximum=100000)
            if minimum and category in ("club", "event"):
                rules[option] = {"minimum_semester": int(minimum)}
            if seats and category == "event":
                rules.setdefault(option, {})["capacity"] = int(seats)
        if rules:
            policy["choice_rules"] = rules
    if re.search(r"(?:require|mandatory).{0,28}(?:document|quotation|attachment)|(?:document|quotation|attachment).{0,15}required", value):
        existing = [item for item in fields if item["type"] == "file"]
        if existing:
            for item in existing:
                item["required"] = True
        else:
            fields.append(dict(DOCUMENT))
    custom_name = re.search(r"\b(?:named|called)\s+[\"']?([\w -]{3,90}?)(?=[\"'.;,]|\s+(?:where|with|that)\b|$)", text, re.I)
    role = "ADMIN" if category in ("admission", "scholarship", "grievance") or re.search(r"admin(?:istrator)? (?:review|approv)", value) else "FACULTY"
    group = "CSE" if category == "leave" and role == "FACULTY" else None
    reviewer_group = re.search(r"(?:faculty|reviewer)\s+(?:in|from)\s+(?:the\s+)?([A-Za-z][\w-]{1,13})\s+(?:department|group)", text, re.I)
    if reviewer_group:
        group = reviewer_group.group(1).upper()
    escalated = category in ("leave", "purchase") and not re.search(r"\b(?:no|without) (?:hod|escalation|second approval)\b", value)
    return dict(name=custom_name.group(1).strip() if custom_name else CATEGORIES[category][0], category=category,
                fields=fields, policy=policy, role=role, group=group, escalate=escalated,
                notify=not bool(re.search(r"\b(?:no|without) notifications?\b", value)),
                allow_corrections="block incomplete" not in value and "no corrections" not in value)


def compose(text, category):
    spec = requirements(text, category)
    nodes, edges = [], []
    def node(key, kind, label, depth, lane=0, **config):
        nodes.append(dict(id=key, type=kind, label=label, config=config, position={"x": lane * 240, "y": depth * 98}))
    def edge(source, target, branch="next"):
        edges.append(dict(id=f"edge_{len(edges)+1}", source=source, target=target, branch=branch))

    names = {item["name"] for item in spec["fields"]}
    node("start", "START", "Application received", 0)
    node("form", "FORM", spec["name"], 1, title=spec["name"], fields=spec["fields"],
         category={"leave":"Leave","event":"Events","purchase":"Purchasing","club":"Membership"}.get(category, CATEGORIES[category][0]),
         policy=spec["policy"], allow_corrections=spec["allow_corrections"],
         urgency_fields=["reason"] if "reason" in names else [],
         date_ranges=[["start_date", "end_date"]] if {"start_date","end_date"} <= names else [])
    node("analysis", "APPLICATION_ANALYSIS", "Analyze application", 2)
    approval_label = {"admission":"Admissions review", "club":"Coordinator review", "event":"Registration review"}.get(category, "Initial review")
    use_eligibility = any(spec["policy"].get(key) is not None for key in ("minimum_marks", "minimum_semester", "deadline"))
    node("review", "APPROVAL", approval_label, 4 if use_eligibility else 3, assigned_role=spec["role"], department=spec["group"],
         instructions="Review submitted information and intelligence signals before recording a decision.")
    edge("start", "form")
    edge("form", "analysis")
    if use_eligibility:
        node("eligibility", "CONDITION", "Meets configured eligibility?", 3, variable="policy.eligible", operator="equals", value=True)
        edge("analysis", "eligibility")
        edge("eligibility", "review", "true")
        if category == "event":
            node("ineligible", "ACTION", "Record ineligible registration", 6, 2, action="set_status", value="INELIGIBLE")
            edge("eligibility", "ineligible", "false")
            edge("ineligible", "notify" if spec["notify"] else "end")
        else:
            node("exception_review", "APPROVAL", "Review eligibility exception", 4, 1, assigned_role=spec["role"], department=spec["group"],
                 instructions="Check the eligibility rule and document the decision. This request is an exception.")
            edge("eligibility", "exception_review", "false")
            edge("exception_review", "approved", "approved")
            edge("exception_review", "rejected", "rejected")
    else:
        edge("analysis", "review")
    if spec["escalate"]:
        approval_name = "HOD review" if category == "leave" else "High-value approval"
        node("threshold", "CONDITION", "Exceeds configured threshold?", 5, variable="duration_days" if category == "leave" else "policy.amount",
             operator="greater_than", value=spec["policy"]["escalation_threshold"])
        node("escalation", "APPROVAL", approval_name, 6, 1, assigned_role="FACULTY" if category == "leave" else "ADMIN",
             department="HOD" if category == "leave" else None)
        edge("review", "threshold", "approved")
        edge("threshold", "escalation", "true")
        edge("threshold", "approved", "false")
        edge("escalation", "approved", "approved")
        edge("escalation", "rejected", "rejected")
    else:
        edge("review", "approved", "approved")
    edge("review", "rejected", "rejected")
    if category == "event":
        node("approved", "ACTION", "Confirm seat or join waitlist", 7, action="event_registration")
    else:
        node("approved", "ACTION", "Record approval", 7, action="set_status", value="APPROVED")
    node("rejected", "ACTION", "Record rejection", 7, 1, action="set_status", value="REJECTED")
    if spec["notify"]:
        node("notify", "NOTIFICATION", "Notify requester", 8, message="Your application status is {{status}}.")
    for key in ("approved", "rejected"):
        edge(key, "notify" if spec["notify"] else "end")
    node("end", "END", "Finish workflow", 9)
    if spec["notify"]:
        edge("notify", "end")
    graph, errors = validate(dict(name=spec["name"], description=f"Intake and decision routing for {CATEGORIES[category][0]}.",
                                  direction="vertical", nodes=nodes, edges=edges))
    return graph, errors, spec
