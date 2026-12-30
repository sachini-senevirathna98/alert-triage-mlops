"""Upload the data, run the ML pipeline and show the result of every step.

python scripts/run_pipeline.py                    normal run
python scripts/run_pipeline.py --label-noise 1    makes a bad model, which must be rejected
"""
import argparse
import json
import os
import sys
import time

import boto3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--label-noise", type=float, default=0.0)
    a = p.parse_args()

    account = boto3.client("sts").get_caller_identity()["Account"]
    region = boto3.session.Session().region_name
    boto3.client("s3").upload_file(f"{ROOT}/data/alerts.csv",
                                   f"sagemaker-alert-triage-{account}-{region}", "data/alerts.csv")
    sfn = boto3.client("stepfunctions")
    kind = "bad-model-test" if a.label_noise else "train"
    run = sfn.start_execution(
        stateMachineArn=f"arn:aws:states:{region}:{account}:stateMachine:alert-triage-pipeline",
        name=f"{kind}-{int(time.time())}", input=json.dumps({"label_noise": a.label_noise}))["executionArn"]
    print("Started", run.split(":")[-1])
    while (result := sfn.describe_execution(executionArn=run))["status"] == "RUNNING":
        time.sleep(5)

    for page in sfn.get_paginator("get_execution_history").paginate(executionArn=run):
        for e in page["events"]:
            if "stateEnteredEventDetails" in e:
                print("  Step:", e["stateEnteredEventDetails"]["name"])
    print("Pipeline status:", result["status"])
    if result["status"] == "SUCCEEDED":
        out = json.loads(result["output"])
        print(json.dumps({"metrics": out["evaluation"]["metrics"], **out["registration"]}, indent=2))
    else:
        print("Reason:", result.get("error"), "-", result.get("cause"))
        sys.exit(1)
