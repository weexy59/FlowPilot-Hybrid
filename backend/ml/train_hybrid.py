"""Train local workflow classifiers and the unsupervised application detector."""
import csv
import hashlib
import json
import os
import random
from pathlib import Path

import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC

from ..models import now, stamp
from .text_data import category_rows, intent_rows
from .train_model import ARTIFACTS

SEED = 37
DATASETS = Path(os.getenv("ML_DATASET_DIR", Path(__file__).parent / "datasets"))
ANOMALY_FIELDS = ("amount_ratio", "duration", "duplicates", "invalid", "missing", "capacity_pressure")


def write_dataset(name, rows):
    DATASETS.mkdir(parents=True, exist_ok=True)
    path = DATASETS / f"{name}.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evaluation(expected, output):
    labels = sorted(set(expected))
    report = classification_report(expected, output, labels=labels, zero_division=0, output_dict=True)
    return dict(accuracy=accuracy_score(expected, output), precision=report["macro avg"]["precision"],
                recall=report["macro avg"]["recall"], macro_f1=report["macro avg"]["f1-score"],
                per_class=report, class_order=labels,
                confusion_matrix=confusion_matrix(expected, output, labels=labels).tolist())


def text_pipeline(estimator):
    return make_pipeline(FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
        ("character", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2)),
    ]), estimator)


def split_groups(rows):
    groups = {row["group"]: row["label"] for row in rows}
    train_keys, held = train_test_split(list(groups), test_size=.34, random_state=SEED, stratify=list(groups.values()))
    validation_keys, test_keys = train_test_split(held, test_size=.5, random_state=SEED,
                                                  stratify=[groups[key] for key in held])
    return tuple([row for row in rows if row["group"] in set(keys)] for keys in (train_keys, validation_keys, test_keys))


def vectors(rows):
    return [row["text"] for row in rows], [row["label"] for row in rows]


def train_text(name, rows):
    train, validation, test = split_groups(rows)
    train_x, train_y = vectors(train)
    valid_x, valid_y = vectors(validation)
    test_x, test_y = vectors(test)
    candidates = {
        "Logistic regression": lambda: LogisticRegression(C=10, max_iter=2000),
        "Linear SVM": lambda: LinearSVC(C=2, random_state=SEED),
    }
    valid = {}
    for key, estimator in candidates.items():
        candidate = text_pipeline(estimator()).fit(train_x, train_y)
        valid[key] = evaluation(valid_y, candidate.predict(valid_x))
    selected = max(valid, key=lambda key: valid[key]["macro_f1"])
    # Calibrate using the scenario-separated validation set. The test set stays untouched.
    from sklearn.frozen import FrozenEstimator
    fitted = text_pipeline(candidates[selected]()).fit(train_x, train_y)
    calibrated = CalibratedClassifierCV(FrozenEstimator(fitted), method="sigmoid").fit(valid_x, valid_y)
    write_dataset(name, [{**row, "split": split} for split, group in zip(("train", "validation", "test"), (train, validation, test))
                         for row in group])
    return calibrated, metadata(name, selected, len(train), len(test), len(rows), evaluation(test_y, calibrated.predict(test_x)), valid)


def anomaly_rows():
    rng = random.Random(SEED)
    for index in range(1200):
        outlier = index % 5 == 0
        values = dict(amount_ratio=round(rng.lognormvariate(-.2, .6), 3), duration=rng.randint(0, 12),
                      duplicates=0, invalid=rng.choices([0, 1], [97, 3])[0],
                      missing=rng.choices([0, 1, 2], [86, 12, 2])[0], capacity_pressure=round(rng.random(), 3))
        if outlier:
            key, value = rng.choice([("amount_ratio", rng.uniform(5, 19)), ("duration", rng.randint(45, 120)),
                                     ("duplicates", rng.randint(2, 6)), ("invalid", rng.randint(3, 10)),
                                     ("missing", rng.randint(4, 9))])
            values[key] = value
        yield {**values, "label": "unusual" if outlier else "typical"}


def anomaly_vector(features):
    return [features.get(key, 0) for key in ANOMALY_FIELDS]


def train_anomaly():
    rows = list(anomaly_rows())
    normal = [row for row in rows[:900] if row["label"] == "typical"]
    test = rows[900:]
    model = IsolationForest(n_estimators=120, contamination=.06, random_state=SEED)
    model.fit([anomaly_vector(row) for row in normal])
    prediction = ["unusual" if value == -1 else "typical" for value in model.predict([anomaly_vector(row) for row in test])]
    write_dataset("anomaly", [{**row, "split": "test" if i >= 900 else "train" if row["label"] == "typical" else "excluded"}
                              for i, row in enumerate(rows)])
    return model, metadata("anomaly", "Isolation Forest", len(normal), len(test), len(rows),
                           evaluation([row["label"] for row in test], prediction))


def metadata(name, algorithm, train_count, test_count, sample_count, test, validation=None):
    fingerprint = hashlib.sha256((DATASETS / f"{name}.csv").read_bytes()).hexdigest()[:10]
    return dict(model=name, algorithm=algorithm, version=f"{name}-v1-{fingerprint}", trained_at=stamp(now()),
                synthetic=True, samples=sample_count, training_samples=train_count, test_samples=test_count,
                test=test, validation=validation or {})


def train_all():
    results = {}
    for name, train in [
        ("workflow_category", lambda: train_text("workflow_category", category_rows())),
        ("workflow_intent", lambda: train_text("workflow_intent", intent_rows())),
        ("anomaly", train_anomaly),
    ]:
        estimator, report = train()
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        # Versioned payload and metadata are loaded together by the inference process.
        temporary = ARTIFACTS / f".{name}-{os.getpid()}.joblib"
        joblib.dump({"estimator": estimator, "metadata": report}, temporary, compress=3)
        temporary.replace(ARTIFACTS / f"{name}.joblib")
        destination = ARTIFACTS / f"{name}_metadata.json"
        temp_json = destination.with_suffix(f".{os.getpid()}.tmp")
        temp_json.write_text(json.dumps(report, indent=2) + "\n")
        temp_json.replace(destination)
        results[name] = report
    return results


if __name__ == "__main__":
    for name, report in train_all().items():
        print(f"{name}: {report['samples']} synthetic examples, held-out macro F1 {report['test']['macro_f1']:.3f}")
