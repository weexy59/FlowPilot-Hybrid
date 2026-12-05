from datetime import date


def policy_for(form, data):
    policy = form.get("policy") or {}
    selection_key = {"event": "event", "club": "club", "admission": "course"}.get(policy.get("category"))
    chosen = str(data.get(selection_key, "")).strip().casefold()
    rule = next((value for key, value in policy.get("choice_rules", {}).items() if key.casefold() == chosen), {})
    return {**policy, **{key: value for key, value in rule.items() if value is not None}}


def policy_context(form, data, submitted, remaining=None):
    policy = policy_for(form, data)
    def number(key, default=None):
        value = data.get(key)
        return value if type(value) in (int, float) else default
    marks = number("marks")
    semester = number("semester")
    deadline = policy.get("deadline")
    try:
        days_to_deadline = (date.fromisoformat(deadline) - submitted.date()).days if deadline else None
    except ValueError:
        days_to_deadline = None
    minimum_marks = policy.get("minimum_marks")
    minimum_semester = policy.get("minimum_semester")
    return {
        "eligible": ((minimum_marks is None or (marks is not None and marks >= minimum_marks))
                     and (minimum_semester is None or (semester is not None and semester >= minimum_semester))
                     and (days_to_deadline is None or days_to_deadline >= 0)),
        "amount": number("quantity", 1) * number("cost", 0),
        "remaining_capacity": remaining, "capacity": policy.get("capacity"),
        "deadline_days": days_to_deadline,
        "escalation_threshold": policy.get("escalation_threshold"),
    }
