import re
from datetime import date

CATEGORICAL = ["category"]
NUMERIC = ["urgency", "days_until", "duration", "documents", "completeness", "flags", "hour", "amount_ratio", "capacity_pressure", "eligibility_risk", "duplicates", "deadline_days"]
DESCRIPTIONS = {
    "category": "Workflow category",
    "urgency": "Urgency terms in configured form fields",
    "days_until": "Time until the requested date",
    "duration": "Requested duration",
    "documents": "Supporting documents",
    "completeness": "Required field completeness",
    "flags": "Validation or consistency signals",
    "hour": "Submission hour (UTC)",
    "amount_ratio": "Purchase amount relative to its review threshold",
    "capacity_pressure": "Share of event capacity already allocated",
    "eligibility_risk": "Configured eligibility requires checking",
    "duplicates": "Potential duplicate signals",
    "deadline_days": "Time remaining until the configured deadline",
}
BASELINE = dict(category="General", urgency=0, days_until=14, duration=3, documents=0,
                completeness=100, flags=0, hour=12, amount_ratio=1, capacity_pressure=0,
                eligibility_risk=0, duplicates=0, deadline_days=14)


def dates(form, data):
    for start_key, end_key in form["date_ranges"]:
        if start_key in data and end_key in data:
            start, end = date.fromisoformat(data[start_key]), date.fromisoformat(data[end_key])
            return start, end
    for field in form["fields"]:
        if field["type"] == "date" and field["name"] in data:
            return date.fromisoformat(data[field["name"]]), None
    return None, None


def extract(form, data, submitted, completeness, flags, context=None):
    text = " ".join(str(data.get(key, "")) for key in form["urgency_fields"]).casefold()
    urgency = len(set(re.findall(r"\b(?:urgent|emergency|immediate|critical|asap|overdue)\b", text)))
    start, end = dates(form, data)
    context = context or {}
    policy = form.get("policy") or {}
    threshold, amount = context.get("escalation_threshold"), context.get("amount", 0)
    capacity, remaining = context.get("capacity"), context.get("remaining_capacity")
    return dict(
        amount_ratio=min(100, amount / threshold) if threshold and policy.get("category") == "purchase" else 0,
        capacity_pressure=1 - remaining / capacity if capacity and remaining is not None else 0,
        eligibility_risk=int(not context.get("eligible", True)),
        duplicates=sum("DUPLICATE" in item["type"] for item in flags),
        deadline_days=context.get("deadline_days"),        category=form["category"], urgency=min(urgency, 3),
        days_until=max(-30, min(90, (start - submitted.date()).days)) if start else None,
        duration=max(0, min(90, (end - start).days + 1)) if start and end else None,
        documents=sum(isinstance(value, dict) for value in data.values()),
        completeness=completeness, flags=len(flags), hour=submitted.hour,
    )
