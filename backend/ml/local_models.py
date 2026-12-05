import pickle
from functools import lru_cache
from pathlib import Path

import joblib

from .train_model import ARTIFACTS

NAMES = ("workflow_category", "workflow_intent", "anomaly")


@lru_cache(maxsize=12)
def _load(name, revision):
    return joblib.load(ARTIFACTS / f"{name}.joblib")


def load(name):
    if name not in NAMES:
        return None
    try:
        artifact = ARTIFACTS / f"{name}.joblib"
        bundle = _load(name, artifact.stat().st_mtime_ns)
        return bundle if isinstance(bundle, dict) and "estimator" in bundle and "metadata" in bundle else None
    except (OSError, EOFError, ValueError, AttributeError, TypeError, ImportError, pickle.UnpicklingError):
        return None


def prediction(name, text):
    bundle = load(name)
    if not bundle:
        return None
    model = bundle["estimator"]
    probabilities = model.predict_proba([text])[0]
    ranked = sorted(zip(model.classes_, probabilities), key=lambda item: -item[1])
    return {"label": str(ranked[0][0]), "confidence": round(float(ranked[0][1]), 4),
            "model_version": bundle["metadata"]["version"],
            "alternatives": [{"label": str(label), "confidence": round(float(probability), 4)}
                             for label, probability in ranked[:3]]}
