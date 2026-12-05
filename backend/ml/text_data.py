"""Generate synthetic paraphrases from distinct, identifiable process scenarios."""

CATEGORIES = {
    "leave": ("Student Leave Application", (
        "student leave after surgery", "permission for absence from lectures", "medical leave with a doctor's note",
        "class absence for family travel", "student sick days and dates", "academic absence for a family emergency",
        "leave from classes for a personal appointment", "faculty approval for a semester absence")),
    "admission": ("Student Registration and Admission", (
        "first-year university admissions", "new student enrolment in a degree", "admission applications with previous marks",
        "freshman applications for an undergraduate course", "college entry and qualification verification", "registration of newly admitted students",
        "review applicant academic transcripts for admission", "select a diploma course and submit admission papers")),
    "event": ("Event Registration", (
        "attendee signup for a campus event", "participants registering for a hackathon", "reserve seats for a workshop",
        "conference registrations with a capacity limit", "festival participant enrollment and waitlist", "seminar registration and seat confirmation",
        "team registration for a coding event", "check availability for a student competition")),
    "purchase": ("Purchase Request", (
        "request to purchase office supplies", "raise a procurement request with vendor quotes", "approve spending for lab materials",
        "buy replacement parts with a cost limit", "review a departmental purchase order", "request funding to purchase classroom software",
        "approve a vendor quotation and quantities", "acquire supplies through a budget approval process")),
    "club": ("Club Membership", (
        "join a student club", "membership intake for the debate society", "apply to join a campus robotics club",
        "review new members for a photography society", "coordinator selects student club members", "enroll in a university interest group",
        "collect motivation for joining the music club", "manage club membership applications and experience")),
    "scholarship": ("Scholarship Application", (
        "apply for a merit scholarship", "review financial aid applications", "tuition scholarship requests",
        "students submit proof for education grants", "process academic bursary applications", "select candidates for a student award",
        "assess funding eligibility for a scholarship", "request tuition assistance and submit documents")),
    "internship": ("Internship Application", (
        "apply for a summer internship", "review student placement applications", "submit a resume for an internship",
        "organize practical training placements", "screen industrial internship candidates", "connect students to work experience placements",
        "manage applications for company internships", "shortlist applicants for a training placement")),
    "equipment": ("Equipment Request", (
        "borrow equipment from the lab", "reserve a department projector", "request a temporary laptop loan",
        "check out a camera for a class", "book lab tools and enter a return date", "request use of shared equipment",
        "approve audio equipment loans", "schedule checkout of a laboratory instrument")),
    "grievance": ("Grievance Submission", (
        "submit a student grievance", "raise a formal campus complaint", "report a concern to student services",
        "request a review of an administrative complaint", "track grievances from students", "file a complaint about a campus service",
        "escalate unresolved student concerns", "collect supporting information for a dispute")),
    "document": ("Document Verification", (
        "verify a student certificate", "validate uploaded identity documents", "check the authenticity of a transcript",
        "submit paperwork for verification", "review academic records for correctness", "certify a copy of a qualification",
        "request verification of a letter", "inspect documents and track verification status")),
    "general": ("General Approval Workflow", (
        "generic manager sign-off", "review a routine internal request", "collect approval for an ordinary department form",
        "route an unspecified permission request to a supervisor", "record a standard yes or no decision", "simple review for internal administration",
        "ask a team lead to sign off on a request", "collect a basic submission and approve it")),
    "custom": ("Custom Workflow", (
        "custom process for allocating rehearsal slots", "bespoke workflow for onboarding mentors", "custom approval for publishing announcements",
        "design an intake for a neighborhood cleanup initiative", "tailored workflow for course feedback review", "custom workflow for assigning peer tutors",
        "handle requests to reserve a community room", "build a custom approval for updating an intranet page")),
}

INTENTS = {
    "create": tuple("create a new workflow for " + x for x in ("leave", "purchases", "registration", "equipment loans", "club intake", "grievances", "scholarships", "event seats")),
    "modify": tuple("modify the existing workflow to " + x for x in ("add a reviewer", "change form fields", "replace the threshold", "remove a notification", "edit the department", "change an approval", "add a delay", "rename a stage")),
    "optimize": tuple("optimize the workflow by checking " + x for x in ("bottlenecks", "redundant approvals", "rejection paths", "unused transitions", "unreachable nodes", "missing escalations", "notifications", "cycle complexity")),
    "analyze": tuple("analyze this application for " + x for x in ("completeness", "priority", "anomalies", "duplicate signals", "validation errors", "missing documents", "eligibility", "overlapping dates")),
    "retrieve": tuple("list applications with " + x for x in ("missing fields", "pending status", "duplicate flags", "critical priority", "incomplete documents", "unusual activity", "a high priority prediction", "unreviewed warnings")),
    "analytics": tuple("count and summarize " + x for x in ("pending applications", "registrations by event", "departmental totals", "approval trends", "event capacity", "workflow usage", "failures by category", "review turnaround")),
    "assistance": tuple("explain how to use " + x for x in ("the workflow editor", "the reviewer workspace", "the priority label", "the account settings", "the notification page", "the demo", "version history", "the model dashboard")),
}

CATEGORY_STYLES = (
    "Create a workflow for {topic}.",
    "I'd like FlowPilot to handle {topic} and track the outcome.",
    "Can we set up {topic}? Include an intake and a decision step.",
    "Please design the process our team needs for {topic}.",
    "Need a flow that deals with {topic}.",
    "Our office would like to automate {topic} and notify applicants.",
    "Design an application form and routing for {topic}.",
)
INTENT_STYLES = (
    "Please {topic}.", "Can you {topic} for me?", "I need to {topic}.",
    "In FlowPilot, {topic}.", "{topic}, if possible.", "I want to {topic} now.",
    "{topic} using this workspace.",
)


def rows(groups, styles):
    return [
        {"text": style.format(topic=topic), "label": label, "group": f"{label}-{index}"}
        for label, topics in groups.items()
        for index, topic in enumerate(topics)
        for style in styles
    ]


def category_rows():
    return rows({key: topics for key, (_, topics) in CATEGORIES.items()}, CATEGORY_STYLES)


def intent_rows():
    return rows(INTENTS, INTENT_STYLES)
