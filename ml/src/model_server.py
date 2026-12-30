"""Serves one approved model version. Runs as its own Lambda function (alert-triage-model).

Each published function version is fixed to one model file, so it can be traced and restored.
"""
import hashlib
import json
import os

import boto3
import joblib
import pandas as pd

_loaded = {}


def load_model():
    if "bundle" not in _loaded:
        bucket, key = os.environ["MODEL_URI"].replace("s3://", "").split("/", 1)
        path = "/tmp/served_model.joblib"
        boto3.client("s3").download_file(bucket, key, path)
        with open(path, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        if digest != os.environ["MODEL_SHA256"]:  # check before loading
            raise RuntimeError("The model file is not the one that was approved")
        _loaded["bundle"] = joblib.load(path)
    return _loaded["bundle"]


def predict(bundle, metrics):
    row = pd.DataFrame([metrics])[bundle["features"]]  # KeyError if a feature is missing
    probability = float(bundle["model"].predict_proba(row)[0, 1])
    return {"actionable": probability >= bundle["threshold"], "probability": round(probability, 4),
            "threshold": round(bundle["threshold"], 4)}


def handler(event, context):
    result = predict(load_model(), event)
    result["model_version"] = int(os.environ["MODEL_VERSION"])
    print(json.dumps(result))
    return result
