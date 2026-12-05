from .feature_engineering import dates


def detect(form, data, previous, invalid):
    flags = [
        {"type": "DATE_INCONSISTENCY" if "date" in message else "INVALID_FIELD",
         "field": field, "message": message}
        for field, message in invalid.items()
    ]
    if data and any(data == other for other in previous):
        flags.append({"type": "POSSIBLE_DUPLICATE", "message": "A previous request contains the same data."})
    start, end = dates(form, data)
    if start and end and start <= end:
        for other in previous:
            before, after = dates(form, other)
            if before and after and max(start, before) <= min(end, after):
                flags.append({"type": "OVERLAPPING_DATES", "message": "Dates overlap a previous request for this workflow."})
                break
        if (end - start).days > 45:
            flags.append({"type": "LONG_DURATION", "message": "The requested period exceeds 45 days."})
    return flags


def policy_flags(form, data, previous, other_identities, missing, context):
    from difflib import SequenceMatcher
    from .local_models import load
    from .train_hybrid import anomaly_vector

    policy = form.get("policy") or {}
    category = policy.get("category")
    fields = policy.get("duplicate_fields", [])
    flags = []
    def fingerprint(record):
        return tuple(" ".join(str(record.get(key, "")).strip().casefold().split()) for key in fields)

    ident = fingerprint(data)
    if fields and all(ident) and any(ident == fingerprint(other) for other in previous):
        flags.append({"type": "DUPLICATE_IDENTIFIERS", "message": "An earlier application from this account has matching reference fields."})
    if category == "event" and data.get("usn") and data.get("event") and any(
        str(row.get("usn", "")).strip().casefold() == str(data["usn"]).strip().casefold()
        and str(row.get("event", "")).strip().casefold() == str(data["event"]).strip().casefold() for row in other_identities
    ):
        flags.append({"type": "DUPLICATE_EVENT_IDENTIFIER", "message": "The event and registration identifier match a submission from another account. Verify the identifier."})
    comparable = str(data.get("item") or data.get("subject") or "").strip().casefold()
    if len(comparable) >= 8 and any(.89 <= SequenceMatcher(None, comparable, str(row.get("item") or row.get("subject") or "").strip().casefold()).ratio() < 1 for row in previous):
        flags.append({"type": "POSSIBLE_SIMILAR_DUPLICATE", "message": "An earlier request from this account has a similar description."})
    if policy and not context.get("eligible", True):
        flags.append({"type": "ELIGIBILITY_REVIEW", "message": "The submitted details do not meet the configured eligibility or deadline rule."})
    file_keys = {field["name"] for field in form["fields"] if field["type"] == "file"}
    for key in sorted(file_keys & set(missing)):
        flags.append({"type": "MISSING_DOCUMENT", "field": key, "message": "A required attachment is missing."})
    threshold = policy.get("escalation_threshold")
    if category == "purchase" and threshold and context["amount"] > 3 * threshold:
        flags.append({"type": "UNUSUAL_SPENDING", "message": "The amount is more than three times the configured escalation threshold."})
    return flags


def statistical_flag(features):
    from .local_models import load
    from .train_hybrid import anomaly_vector

    model = load("anomaly")
    if model and model["estimator"].predict([anomaly_vector(features)])[0] == -1:
        return {"type": "STATISTICAL_OUTLIER", "message": "The combination of validation, timing, capacity, or amount signals is unusual in the synthetic reference model."}
    return None
