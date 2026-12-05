from .workflow_schema import validate


def field(name, label, kind="text", **options):
    return dict(name=name, label=label, type=kind, required=True, **options)


def standard(name, category, description, fields, dates=None, document=False, hod=False):
    nodes, edges = [], []

    def node(key, kind, label, x, y=0, **config):
        nodes.append(dict(id=key, type=kind, label=label, config=config, position=dict(x=-110 if key.endswith(("_action", "_notice")) and y == 0 else 110 if y == 170 else 0,
                                                                      y=round(x / 240) * 88)))

    def edge(source, target, branch="next"):
        edges.append(dict(id=f"e_{source}_{target}_{branch}", source=source, target=target, branch=branch))

    node("start", "START", "Request started", 0)
    node("form", "FORM", name, 240, title=name, fields=fields, category=category,
         date_ranges=dates or [], urgency_fields=["reason"] if any(item["name"] == "reason" for item in fields) else [],
         allow_corrections=document)
    node("analysis", "APPLICATION_ANALYSIS", "Analyze application", 480)
    node("review", "APPROVAL", "Faculty review", 720, department="CSE" if hod else None, instructions="Review the application and its supporting information.")
    edge("start", "form")
    edge("form", "analysis")
    edge("analysis", "review")
    if hod:
        node("length", "CONDITION", "More than three days?", 960, variable="duration_days", operator="greater_than", value=3)
        node("hod", "APPROVAL", "HOD review", 1200, assigned_role="FACULTY", department="HOD",
             instructions="Review the extended leave request.")
        edge("review", "length", "approved")
        edge("length", "hod", "true")
        edge("length", "approved_action", "false")
        edge("hod", "approved_action", "approved")
        edge("hod", "rejected_action", "rejected")
    else:
        edge("review", "approved_action", "approved")
    edge("review", "rejected_action", "rejected")
    for y, decision, status in [(0, "approved", "APPROVED"), (170, "rejected", "REJECTED")]:
        node(f"{decision}_action", "ACTION", f"Mark as {decision}", 1440, y,
             action="set_status", value=status)
        node(f"{decision}_notice", "NOTIFICATION", f"Send {decision} update", 1680, y,
             title=f"Application {decision}", message=f"Your {name.lower()} request was {decision}.")
        edge(f"{decision}_action", f"{decision}_notice")
        edge(f"{decision}_notice", "end")
    node("end", "END", "Request closed", 1920, 80)
    graph, errors = validate(dict(name=name, description=description, direction="vertical", nodes=nodes, edges=edges))
    if errors:
        raise ValueError(errors)
    return category, graph


def event_template():
    name = "Event Registration and Waitlist"
    category = "Events"
    values = [
        ("start", "START", "Registration opened", {}),
        ("form", "FORM", "Event registration", dict(
            title="Event registration", category=category, fields=[
                field("name", "Name"), field("email", "Email", "email"),
                field("session", "Session", "select", options=["Morning", "Afternoon"]),
            ])),
        ("review", "APPROVAL", "Confirm seat availability", {"instructions": "Approve for a confirmed seat, or decline to place the requester on the waitlist."}),
        ("confirmed", "ACTION", "Confirm registration", {"action": "set_status", "value": "CONFIRMED"}),
        ("waitlist", "ACTION", "Join waitlist", {"action": "set_status", "value": "WAITLISTED"}),
        ("notice", "NOTIFICATION", "Notify attendee", {"message": "Your registration status is {{status}}."}),
        ("end", "END", "Registration recorded", {}),
    ]
    nodes = [dict(id=key, type=kind, label=label, config=config,
                  position={"x": (index if index < 4 else index - 1) * 240, "y": 140 if key == "waitlist" else 0})
             for index, (key, kind, label, config) in enumerate(values)]
    links = [("start", "form", "next"), ("form", "review", "next"), ("review", "confirmed", "approved"),
             ("review", "waitlist", "rejected"), ("confirmed", "notice", "next"),
             ("waitlist", "notice", "next"), ("notice", "end", "next")]
    edges = [dict(id=f"e_{source}_{target}", source=source, target=target, branch=branch) for source, target, branch in links]
    graph, errors = validate(dict(name=name, description="Collect event registrations and manage seat decisions.", nodes=nodes, edges=edges))
    if errors:
        raise ValueError(errors)
    return category, graph


def definitions():
    leave = [field("student_name", "Student name"), field("usn", "USN"),
             field("department", "Department", "select", options=["CSE", "ISE", "ECE", "EEE"]),
             field("reason", "Leave reason", "textarea"), field("start_date", "Start date", "date"),
             field("end_date", "End date", "date"), field("supporting_document", "Supporting document", "file")]
    return [
        standard("Student Leave Approval", "Leave", "Review absence requests with faculty and HOD escalation.", leave,
                 dates=[("start_date", "end_date")], document=True, hod=True),
        event_template(),
        standard("Purchase Request and Approval", "Purchasing", "Request authorization for an institutional purchase.",
                 [field("item", "Item"), field("cost", "Estimated cost", "number", min=0), field("reason", "Justification", "textarea")]),
        standard("Student Club Membership Approval", "Membership", "Collect and review applications for club membership.",
                 [field("name", "Full name"), field("club", "Club", "radio", options=["Robotics", "Debate", "Photography"]),
                  field("reason", "Why do you want to join?", "textarea"), field("agreement", "I agree to the club guidelines", "checkbox")]),
        standard("Document Verification Request", "Documents", "Collect a document for a faculty verification decision.",
                 [field("email", "Contact email", "email"), field("document", "Document", "file")], document=True),
    ]
