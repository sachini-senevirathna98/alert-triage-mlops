"""Tests for the model, the quality gate and the pipeline definition."""
import json
import shutil
import tarfile
from unittest.mock import MagicMock

import inference
import pandas as pd
import pipeline_handler
import pytest
from conftest import ROOT
from local_gate_test import run
from prepare import split
from train import train_model

DATA = pd.read_csv(f"{ROOT}/data/alerts.csv")


def test_good_model_passes_gate():
    assert run(0.0)[1] == []


def test_bad_model_is_rejected():
    assert run(1.0)[1] != []


def test_split_is_by_time():
    train, validation, test = split(DATA)
    assert train.timestamp.max() < validation.timestamp.min()
    assert validation.timestamp.max() < test.timestamp.min()


def test_bad_data_stops_the_pipeline():
    with pytest.raises(ValueError):
        split(DATA.drop(columns="error_rate"))


def test_inference_code_on_sample_requests():
    train, validation, _ = split(DATA)
    bundle = train_model(train, validation)
    for name, expected in [("actionable", True), ("noise", False)]:
        with open(f"{ROOT}/data/sample_requests/{name}.json") as fh:
            row = inference.input_fn(json.dumps(json.load(fh)["metrics"]))
        body, _ = inference.output_fn(inference.predict_fn(row, bundle))
        assert json.loads(body)["actionable"] is expected


class FakeS3:
    """Keeps files in a folder in place of a bucket."""

    def __init__(self, folder):
        self.folder = folder

    def upload_file(self, path, bucket, key):
        target = self.folder / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target)

    def download_file(self, bucket, key, path):
        shutil.copy(self.folder / key, path)

    def put_object(self, Bucket, Key, Body):
        (self.folder / Key).write_bytes(Body)


def run_pipeline(folder, monkeypatch, label_noise):
    """Follow the real state machine definition with the real step code."""
    s3, registry = FakeS3(folder), MagicMock()
    registry.create_model_package.return_value = {"ModelPackageArn": "arn:test/1"}
    monkeypatch.setattr(pipeline_handler.boto3, "client", {"s3": s3, "sagemaker": registry}.__getitem__)
    monkeypatch.setattr(pipeline_handler, "WORK", str(folder / "work"))
    monkeypatch.setattr(pipeline_handler, "HERE", f"{ROOT}/config")
    s3.upload_file(f"{ROOT}/data/alerts.csv", "b", "data/alerts.csv")
    with open(f"{ROOT}/infra/pipeline.asl.json") as fh:
        machine = json.load(fh)
    path, name, state = [], machine["StartAt"], {"label_noise": label_noise}
    while name:
        step = machine["States"][name]
        path.append(name)
        if step["Type"] == "Task":
            event = {"step": step["Parameters"]["step"], "run": "test-run", "label_noise": label_noise,
                     "metrics": state.get("evaluation", {}).get("metrics")}
            state[step["ResultPath"][2:]] = json.loads(json.dumps(pipeline_handler.handler(event, None)))
            name = step.get("Next")
        elif step["Type"] == "Choice":
            name = step["Choices"][0]["Next"] if state["evaluation"]["gate_passed"] else step["Default"]
        else:
            name = None
    return path, state, registry


def test_pipeline_registers_a_good_model_as_pending(tmp_path, monkeypatch):
    path, state, registry = run_pipeline(tmp_path, monkeypatch, 0)
    assert path == ["TrainModel", "EvaluateModel", "QualityGate", "RegisterModel"]
    request = registry.create_model_package.call_args.kwargs
    assert request["ModelApprovalStatus"] == "PendingManualApproval"
    with tarfile.open(tmp_path / "runs/test-run/model.tar.gz") as tar:
        assert sorted(tar.getnames()) == ["code/inference.py", "model.joblib"]


def test_pipeline_rejects_a_bad_model(tmp_path, monkeypatch):
    path, state, registry = run_pipeline(tmp_path, monkeypatch, 1)
    assert path[-1] == "RejectModel"
    assert "precision" in state["evaluation"]["reason"]
    registry.create_model_package.assert_not_called()
