"""The steps of the ML pipeline. AWS Step Functions calls this Lambda function once per step.

train    -> check and split the data, train, save the model to S3
evaluate -> score the model on unseen data and check it against gate.json
register -> add a new version to the model registry (DynamoDB), waiting for approval
"""
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone

import boto3
import joblib
import pandas as pd

from evaluate import check_gate, evaluate
from prepare import split
from train import train_model

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = "/tmp/work"
REGISTRY_TABLE = "alert-triage-registry"


def step_train(event, s3, bucket, folder):
    s3.download_file(bucket, "data/alerts.csv", f"{WORK}/alerts.csv")
    train, validation, _ = split(pd.read_csv(f"{WORK}/alerts.csv"))  # test part is not used here
    bundle = train_model(train, validation, float(event.get("label_noise", 0)))
    joblib.dump(bundle, f"{WORK}/model.joblib")
    s3.upload_file(f"{WORK}/model.joblib", bucket, f"{folder}/model.joblib")
    return {"model": f"s3://{bucket}/{folder}/model.joblib", "training_rows": len(train)}


def step_evaluate(event, s3, bucket, folder):
    s3.download_file(bucket, "data/alerts.csv", f"{WORK}/alerts.csv")
    s3.download_file(bucket, f"{folder}/model.joblib", f"{WORK}/model.joblib")
    _, _, test = split(pd.read_csv(f"{WORK}/alerts.csv"))
    metrics = evaluate(joblib.load(f"{WORK}/model.joblib"), test)
    with open(f"{WORK}/model.joblib", "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    with open(f"{HERE}/gate.json") as fh:
        gate = json.load(fh)
    failures = check_gate(metrics, gate)
    report = {"metrics": metrics, "gate": gate, "gate_passed": not failures,
              "reason": "; ".join(failures) or "All limits met", "model_sha256": digest}
    # The report is kept for passed and for rejected models.
    s3.put_object(Bucket=bucket, Key=f"{folder}/evaluation.json", Body=json.dumps(report, indent=2).encode())
    return report


def step_register(event, s3, bucket, folder):
    evaluation = event["evaluation"]
    if not evaluation["gate_passed"]:  # second check, in case the pipeline is changed by mistake
        raise ValueError("A model that failed the gate cannot be registered")
    table = boto3.resource("dynamodb").Table(REGISTRY_TABLE)
    version = max([int(i["version"]) for i in table.scan(ConsistentRead=True)["Items"]], default=0) + 1
    item = {
        "version": version,
        "status": "PendingManualApproval",  # a person must approve it
        "model_uri": f"s3://{bucket}/{folder}/model.joblib",
        "model_sha256": evaluation["model_sha256"],
        "image_uri": os.environ["IMAGE_URI"],
        "git_commit": os.environ["GIT_COMMIT"],
        "pipeline_run": event["run"],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metrics": {k: f"{evaluation['metrics'][k]:.3f}"
                    for k in ("recall", "precision", "pr_auc", "worst_tier_recall")},
    }
    # A version number can be used only once, so an old version can never be overwritten here.
    table.put_item(Item=item, ConditionExpression="attribute_not_exists(version)")
    return {"model_version": version, "status": item["status"]}


STEPS = {"train": step_train, "evaluate": step_evaluate, "register": step_register}


def handler(event, context):
    shutil.rmtree(WORK, ignore_errors=True)  # Lambda can reuse /tmp from an earlier step
    os.makedirs(WORK)
    result = STEPS[event["step"]](event, boto3.client("s3"), os.environ["ARTIFACT_BUCKET"], f"runs/{event['run']}")
    print(json.dumps({"step": event["step"], **result}))
    return result
