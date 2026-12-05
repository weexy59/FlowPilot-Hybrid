def completeness(form, missing, invalid):
    required = {field["name"] for field in form["fields"] if field["required"]}
    deficient = required & (set(missing) | invalid.keys())
    score = round(100 * (len(required) - len(deficient)) / len(required)) if required else 100
    status = "INCOMPLETE" if missing else ("NEEDS_REVIEW" if invalid else "COMPLETE")
    return status, score
