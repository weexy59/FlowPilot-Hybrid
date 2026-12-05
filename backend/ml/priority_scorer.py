import os

CLASSES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
CATEGORY_WEIGHT = {"Leave": 3, "Documents": 2, "Purchasing": 4, "Events": 0, "Membership": 0}


def score(features):
    days = features["days_until"]
    proximity = max(0, 32 - max(0, days) * 4) if days is not None else 0
    return int(max(0, min(100, 14 + proximity + 17 * features["urgency"]
                            + min(12, (features["duration"] or 0) * 2)
                            + CATEGORY_WEIGHT.get(features["category"], 0)
                            + features["completeness"] / 10 - features["flags"] * 3)))


def label(value):
    thresholds = [int(part) for part in os.getenv("PRIORITY_THRESHOLDS", "40,70,85").split(",")]
    if len(thresholds) != 3 or thresholds != sorted(set(thresholds)) or not all(0 < item < 100 for item in thresholds):
        raise ValueError("PRIORITY_THRESHOLDS requires three increasing integers between 0 and 100.")
    return CLASSES[sum(value >= threshold for threshold in thresholds)]
