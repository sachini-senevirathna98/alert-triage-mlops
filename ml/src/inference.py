"""Runs inside the SageMaker endpoint."""
import json
import os

import joblib
import pandas as pd


def model_fn(model_dir):
    return joblib.load(os.path.join(model_dir, "model.joblib"))


def input_fn(body, content_type="application/json"):
    if content_type != "application/json":
        raise ValueError("Only application/json is supported")
    return json.loads(body)


def predict_fn(data, bundle):
    row = pd.DataFrame([data])[bundle["features"]]  # KeyError if a feature is missing
    prob = float(bundle["model"].predict_proba(row)[0, 1])
    return {"probability": round(prob, 4), "threshold": round(bundle["threshold"], 4),
            "actionable": prob >= bundle["threshold"]}


def output_fn(prediction, accept="application/json"):
    return json.dumps(prediction), "application/json"
