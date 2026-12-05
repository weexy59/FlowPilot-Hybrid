from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from .priority_scorer import CLASSES


def evaluate(expected, predictions):
    report = classification_report(expected, predictions, labels=list(CLASSES), output_dict=True, zero_division=0)
    return {
        "accuracy": accuracy_score(expected, predictions),
        "macro_f1": report["macro avg"]["f1-score"],
        "urgent_recall": (report["HIGH"]["recall"] + report["CRITICAL"]["recall"]) / 2,
        "per_class": report,
        "confusion_matrix": confusion_matrix(expected, predictions, labels=list(CLASSES)).tolist(),
        "class_order": list(CLASSES),
    }
