"""Tests for the model, the quality gate and the pipeline definition."""
import hashlib
import json
import shutil
from unittest.mock import MagicMock

import joblib
import model_server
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


def test_model_server_answers_and_checks_the_file(tmp_path, monkeypatch):
    train, validation, _ = split(DATA)
    path = tmp_path / "model.joblib"
    joblib.dump(train_model(train, validation), path)
    monkeypatch.setattr(model_server.boto3, "client", lambda name: MagicMock(
        download_file=lambda bucket, key, target: shutil.copy(path, target)))
    monkeypatch.setenv("MODEL_URI", "s3://bucket/runs/x/model.joblib")
    monkeypatch.setenv("MODEL_VERSION", "3")
    monkeypatch.setattr(model_server, "_loaded", {})
    monkeypatch.setenv("MODEL_SHA256", "wrong")
    with pytest.raises(RuntimeError, match="not the one that was approved"):
        model_server.handler({}, None)

    monkeypatch.setenv("MODEL_SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
    for name, expected in [("actionable", True), ("noise", False)]:
        with open(f"{ROOT}/data/sample_requests/{name}.json") as fh:
            answer = model_server.handler(json.load(fh)["metrics"], None)
        assert json.loads(json.dumps(answer))["actionable"] is expected and answer["model_version"] == 3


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
    s3, table = FakeS3(folder), MagicMock()
    table.scan.return_value = {"Items": [{"version": 1}, {"version": 2}]}
    monkeypatch.setattr(pipeline_handler.boto3, "client", {"s3": s3}.__getitem__)
    monkeypatch.setattr(pipeline_handler.boto3, "resource", lambda name: MagicMock(Table=lambda t: table))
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
                     "evaluation": state.get("evaluation")}
            state[step["ResultPath"][2:]] = json.loads(json.dumps(pipeline_handler.handler(event, None)))
            name = step.get("Next")
        elif step["Type"] == "Choice":
            name = step["Choices"][0]["Next"] if state["evaluation"]["gate_passed"] else step["Default"]
        else:
            name = None
    return path, state, table


def test_pipeline_registers_a_good_model_as_pending(tmp_path, monkeypatch):
    path, state, table = run_pipeline(tmp_path, monkeypatch, 0)
    assert path == ["TrainModel", "EvaluateModel", "QualityGate", "RegisterModel"]
    item = table.put_item.call_args.kwargs["Item"]
    assert item["version"] == 3 and item["status"] == "PendingManualApproval"
    model = tmp_path / "runs/test-run/model.joblib"
    assert item["model_sha256"] == hashlib.sha256(model.read_bytes()).hexdigest()


def test_pipeline_rejects_a_bad_model(tmp_path, monkeypatch):
    path, state, table = run_pipeline(tmp_path, monkeypatch, 1)
    assert path[-1] == "RejectModel"
    assert "precision" in state["evaluation"]["reason"]
    table.put_item.assert_not_called()
