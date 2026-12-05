import csv
import json
import os
import random
from pathlib import Path

import joblib
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from ..models import now, stamp
from .feature_engineering import CATEGORICAL, NUMERIC
from .model_evaluation import evaluate
from .priority_scorer import CATEGORY_WEIGHT

ARTIFACTS = Path(os.getenv("ML_ARTIFACT_DIR", Path(__file__).parent / "artifacts"))
VERSION = "priority-synthetic-v2"
SEED = 47


def dataset(size=1800):
    rng = random.Random(SEED)
    rows, labels = [], []
    categories = list(CATEGORY_WEIGHT) + ["General", "Student Registration and Admission", "Scholarship Application", "Internship Application", "Equipment Request", "Grievance Submission"]
    for _ in range(size):
        category = rng.choice(categories)
        urgency = rng.choices(range(4), weights=[43, 27, 21, 9])[0]
        days = rng.choices([None, rng.randint(-2, 5), rng.randint(6, 50)], weights=[1, 5, 4])[0]
        duration = rng.choice([None, rng.randint(1, 4), rng.randint(5, 35)])
        completeness = rng.choices([65, 80, 100], weights=[1, 2, 7])[0]
        flags = rng.choices([0, 1, 2], weights=[8, 2, 1])[0]
        documents = rng.randint(0, 2)
        hour = rng.randint(0, 23)
        ratio = rng.lognormvariate(-.3, .8) if category == "Purchasing" else 0
        capacity = rng.random() if category == "Events" else 0
        risk = rng.choices([0, 1], weights=[8, 2])[0]
        duplicate = rng.choices([0, 1], weights=[9, 1])[0]
        deadline = rng.choice([None, None, rng.randint(0, 30)])
        proximity = max(0, 33 - max(0, days) * 4) if days is not None else 0
        severity = (12 + 18 * urgency + proximity + CATEGORY_WEIGHT.get(category, 0)
                    + min(10, duration or 0) + completeness / 12 + documents * 2
                    - flags * 4 + min(12, ratio * 4) + capacity * 8 + risk * 4 + duplicate * 2
                    + (max(0, 8 - deadline) if deadline is not None else 0) + rng.gauss(0, 9))
        labels.append("CRITICAL" if severity >= 87 else "HIGH" if severity >= 68 else "MEDIUM" if severity >= 40 else "LOW")
        row = dict(category=category, urgency=urgency, days_until=days, duration=duration,
                   documents=documents, completeness=completeness, flags=flags, hour=hour, amount_ratio=ratio,
                   capacity_pressure=capacity, eligibility_risk=risk, duplicates=duplicate, deadline_days=deadline)
        rows.append({key: value for key, value in row.items() if value is not None})
    return rows, labels


def train():
    rows, labels = dataset()
    if len(set(labels)) != 4 or len(rows) != len(labels):
        raise RuntimeError("Synthetic dataset does not contain the expected labels.")
    train_x, hold_x, train_y, hold_y = train_test_split(rows, labels, test_size=.30, stratify=labels, random_state=SEED)
    validation_x, test_x, validation_y, test_y = train_test_split(hold_x, hold_y, test_size=.50, stratify=hold_y, random_state=SEED)
    encoder = DictVectorizer(sparse=False).fit(train_x)
    names = list(encoder.get_feature_names_out())
    # NaN keeps missing numeric values distinct from a real zero during preprocessing.
    def prepare(rows):
        return [{**{key: float("nan") for key in NUMERIC}, **row} for row in rows]
    numeric = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    candidates = [
        LogisticRegression(max_iter=1000), DecisionTreeClassifier(max_depth=6, random_state=SEED),
        RandomForestClassifier(n_estimators=160, max_depth=9, random_state=SEED),
        GradientBoostingClassifier(max_depth=2, random_state=SEED),
    ]
    reports, fitted = {}, {}
    for estimator in candidates:
        preprocess = ColumnTransformer(
            [("numeric", numeric, [names.index(key) for key in NUMERIC]),
             ("category", "passthrough", [i for i, name in enumerate(names) if name.startswith(CATEGORICAL[0] + "=")])]
        )
        pipeline = make_pipeline(DictVectorizer(sparse=False), preprocess, estimator)
        pipeline.fit(prepare(train_x), train_y)
        name = type(estimator).__name__
        fitted[name] = pipeline
        reports[name] = evaluate(validation_y, pipeline.predict(prepare(validation_x)))
    winner = max(reports, key=lambda name: reports[name]["macro_f1"] * .75 + reports[name]["urgent_recall"] * .25)
    pipeline = fitted[winner]
    metadata = {
        "model_name": winner, "model_version": VERSION, "dataset_version": "synthetic-1800-v2",
        "synthetic": True, "seed": SEED, "samples": len(rows), "validation": reports, "trained_at": stamp(now()),
        "training_samples": len(train_x), "test_samples": len(test_x),
        "test": evaluate(test_y, pipeline.predict(prepare(test_x))),
    }
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    temporary = ARTIFACTS / f".priority-{os.getpid()}.joblib"
    joblib.dump(pipeline, temporary, compress=3)
    temporary.replace(ARTIFACTS / "priority_model.joblib")
    temp_json = ARTIFACTS / f".priority-{os.getpid()}.json"
    temp_json.write_text(json.dumps(metadata, indent=2) + "\n")
    temp_json.replace(ARTIFACTS / "model_metadata.json")
    output = Path(os.getenv("ML_DATASET_DIR", Path(__file__).parent / "datasets"))
    output.mkdir(parents=True, exist_ok=True)
    with (output / "priority.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=[*CATEGORICAL, *NUMERIC, "label", "split"])
        writer.writeheader()
        for split, values, outcomes in [("train", train_x, train_y), ("validation", validation_x, validation_y), ("test", test_x, test_y)]:
            writer.writerows({**row, "label": outcome, "split": split} for row, outcome in zip(values, outcomes))
    return metadata


if __name__ == "__main__":
    print(json.dumps(train(), indent=2))
