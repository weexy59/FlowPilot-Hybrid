import json
import math
from functools import lru_cache
from pickle import UnpicklingError

import joblib

from .feature_engineering import BASELINE, DESCRIPTIONS
from .train_model import ARTIFACTS


@lru_cache(maxsize=2)
def load_model(model_revision, metadata_revision):
    return joblib.load(ARTIFACTS / "priority_model.joblib"), json.loads(
        (ARTIFACTS / "model_metadata.json").read_text()
    )


def predict(features):
    try:
        model, metadata = load_model((ARTIFACTS / "priority_model.joblib").stat().st_mtime_ns,
                                     (ARTIFACTS / "model_metadata.json").stat().st_mtime_ns)
        row = {key: (math.nan if value is None else value) for key, value in features.items()}
        comparisons = [row, *({**row, key: value} for key, value in BASELINE.items())]
        outputs = model.predict_proba(comparisons)
        index = int(outputs[0].argmax())
        confidence = float(outputs[0][index])
        impacts = sorted(
            ((confidence - outputs[i][index], key) for i, key in enumerate(BASELINE, start=1)),
            reverse=True,
        )
        reasons = [f"{DESCRIPTIONS[key]} increased the predicted class probability by {delta:.0%} compared with the reference value."
                   for delta, key in impacts[:3] if delta >= .03]
        return str(model.classes_[index]), round(confidence, 4), metadata, reasons
    except (OSError, ValueError, ImportError, AttributeError, EOFError, UnpicklingError, TypeError):
        return None, None, None, []
