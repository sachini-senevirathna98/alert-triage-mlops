"""The steps of the ML pipeline. AWS Step Functions calls this Lambda function once per step.

train    -> check and split the data, train, save model.tar.gz to S3
evaluate -> score the model on unseen data and check it against gate.json
register -> add the model to the SageMaker Model Registry, waiting for approval
"""
import json
import os
import shutil
import tarfile

import boto3
import joblib
import pandas as pd

from evaluate import check_gate, evaluate
from prepare import split
from train import save_model, train_model

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = "/tmp/work"
MODEL_GROUP = "alert-triage"
# Amazon's scikit-learn container. The endpoint uses it to run inference.py.
SERVING_IMAGE = "683313688378.dkr.ecr.us-east-1.amazonaws.com/sagemaker-scikit-learn:1.4-2-cpu-py3"


def step_train(event, s3, bucket, folder):
    s3.download_file(bucket, "data/alerts.csv", f"{WORK}/alerts.csv")
    train, validation, _ = split(pd.read_csv(f"{WORK}/alerts.csv"))  # test part is not used here
    bundle = train_model(train, validation, float(event.get("label_noise", 0)))
    save_model(bundle, f"{WORK}/model.tar.gz")
    s3.upload_file(f"{WORK}/model.tar.gz", bucket, f"{folder}/model.tar.gz")
    return {"model": f"s3://{bucket}/{folder}/model.tar.gz", "training_rows": len(train)}


def step_evaluate(event, s3, bucket, folder):
    s3.download_file(bucket, "data/alerts.csv", f"{WORK}/alerts.csv")
    s3.download_file(bucket, f"{folder}/model.tar.gz", f"{WORK}/model.tar.gz")
    with tarfile.open(f"{WORK}/model.tar.gz") as tar:
        tar.extractall(f"{WORK}/model", filter="data")
    _, _, test = split(pd.read_csv(f"{WORK}/alerts.csv"))
    metrics = evaluate(joblib.load(f"{WORK}/model/model.joblib"), test)
    with open(f"{HERE}/gate.json") as fh:
        gate = json.load(fh)
    failures = check_gate(metrics, gate)
    report = {"metrics": metrics, "gate": gate, "gate_passed": not failures,
              "reason": "; ".join(failures) or "All limits met"}
    # The report is kept for passed and for rejected models.
    s3.put_object(Bucket=bucket, Key=f"{folder}/evaluation.json", Body=json.dumps(report, indent=2).encode())
    return report


def step_register(event, s3, bucket, folder):
    metrics = event["metrics"]
    package = boto3.client("sagemaker").create_model_package(
        ModelPackageGroupName=MODEL_GROUP,
        ModelPackageDescription=f"Pipeline run {event['run']}",
        ModelApprovalStatus="PendingManualApproval",  # a person must approve it
        InferenceSpecification={
            "Containers": [{
                "Image": SERVING_IMAGE, "ModelDataUrl": f"s3://{bucket}/{folder}/model.tar.gz",
                "Environment": {"SAGEMAKER_PROGRAM": "inference.py",
                                "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code"}}],
            "SupportedContentTypes": ["application/json"],
            "SupportedResponseMIMETypes": ["application/json"],
            "SupportedRealtimeInferenceInstanceTypes": ["ml.t2.medium", "ml.m5.large"],
            "SupportedTransformInstanceTypes": ["ml.m5.large"]},
        ModelMetrics={"ModelQuality": {"Statistics": {
            "ContentType": "application/json", "S3Uri": f"s3://{bucket}/{folder}/evaluation.json"}}},
        CustomerMetadataProperties={
            "git_commit": os.environ.get("GIT_COMMIT", "local"),
            **{k: f"{metrics[k]:.3f}" for k in ("recall", "precision", "pr_auc", "worst_tier_recall")}})
    return {"model_package": package["ModelPackageArn"], "status": "PendingManualApproval"}


STEPS = {"train": step_train, "evaluate": step_evaluate, "register": step_register}


def handler(event, context):
    shutil.rmtree(WORK, ignore_errors=True)  # Lambda can reuse /tmp from an earlier step
    os.makedirs(WORK)
    result = STEPS[event["step"]](event, boto3.client("s3"), os.environ["ARTIFACT_BUCKET"], f"runs/{event['run']}")
    print(json.dumps({"step": event["step"], **result}))
    return result
