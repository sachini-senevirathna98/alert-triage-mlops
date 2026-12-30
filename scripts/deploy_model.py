"""Deploy an APPROVED model version, prove which version is live, and undo if checks fail.

python scripts/deploy_model.py                 newest approved version
python scripts/deploy_model.py --version 1     a chosen version (this is also the rollback)
python scripts/deploy_model.py --verify-only   show what is live now
"""
import argparse
import json
import os
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUP = ENDPOINT = "alert-triage"


def find_package(sm, version=None):
    pages = sm.get_paginator("list_model_packages").paginate(
        ModelPackageGroupName=GROUP, SortBy="CreationTime", SortOrder="Descending")
    packages = [p for page in pages for p in page["ModelPackageSummaryList"]]
    for p in packages:
        if version is not None and p["ModelPackageVersion"] != version:
            continue
        if p["ModelApprovalStatus"] == "Approved":
            return p
        if version is not None:
            sys.exit(f"STOPPED: version {version} is {p['ModelApprovalStatus']}, not Approved.")
    sys.exit("STOPPED: no approved model version was found.")


def live_state(sm):
    """Follow endpoint -> config -> model -> model package."""
    ep = sm.describe_endpoint(EndpointName=ENDPOINT)
    variant = sm.describe_endpoint_config(
        EndpointConfigName=ep["EndpointConfigName"])["ProductionVariants"][0]
    model = sm.describe_model(ModelName=variant["ModelName"])
    return {"endpoint_status": ep["EndpointStatus"], "endpoint_config": ep["EndpointConfigName"],
            "variant": variant["VariantName"],
            "model_package": model["PrimaryContainer"]["ModelPackageName"]}


def smoke_test(runtime, expected_variant):
    """Send two known cases and check the answers and the version that replied."""
    for name, expected in [("actionable", True), ("noise", False)]:
        with open(f"{ROOT}/data/sample_requests/{name}.json") as fh:
            metrics = json.load(fh)["metrics"]
        r = runtime.invoke_endpoint(EndpointName=ENDPOINT, ContentType="application/json",
                                    Body=json.dumps(metrics))
        answer, variant = json.loads(r["Body"].read()), r["InvokedProductionVariant"]
        ok = answer["actionable"] == expected and variant == expected_variant
        print(f"  {name:<12}{answer}  served by {variant}  {'OK' if ok else 'WRONG'}")
        if not ok:
            return False
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--version", type=int)
    p.add_argument("--verify-only", action="store_true")
    a = p.parse_args()
    account = boto3.client("sts").get_caller_identity()["Account"]
    role = f"arn:aws:iam::{account}:role/AmazonSageMaker-AlertTriage-Execution"
    sm = boto3.client("sagemaker")
    runtime = boto3.client("sagemaker-runtime", config=Config(read_timeout=70))

    if a.verify_only:
        state = live_state(sm)
        print(json.dumps(state, indent=2))
        sys.exit(0 if smoke_test(runtime, state["variant"]) else 1)

    package = find_package(sm, a.version)
    version = package["ModelPackageVersion"]
    name = f"{GROUP}-v{version}-{int(time.time())}"
    print(f"Deploying approved version {version}: {package['ModelPackageArn']}")

    sm.create_model(ModelName=name, ExecutionRoleArn=role,
                    PrimaryContainer={"ModelPackageName": package["ModelPackageArn"]})
    # The variant is named after the version, so every reply says which version answered.
    sm.create_endpoint_config(EndpointConfigName=name, ProductionVariants=[{
        "VariantName": f"v{version}", "ModelName": name,
        "ServerlessConfig": {"MemorySizeInMB": 2048, "MaxConcurrency": 2}}])

    try:
        previous = sm.describe_endpoint(EndpointName=ENDPOINT)["EndpointConfigName"]
        sm.update_endpoint(EndpointName=ENDPOINT, EndpointConfigName=name)
    except ClientError as err:
        if "Could not find" not in str(err):
            raise
        previous = None
        sm.create_endpoint(EndpointName=ENDPOINT, EndpointConfigName=name)
    waiter = sm.get_waiter("endpoint_in_service")
    waiter.wait(EndpointName=ENDPOINT)

    state = live_state(sm)
    passed = state["endpoint_config"] == name and state["model_package"] == package["ModelPackageArn"]
    passed = passed and smoke_test(runtime, f"v{version}")
    record = {"version": version, "previous_config": previous, "passed": passed, **state}
    with open("deployment_record.json", "w") as fh:
        json.dump(record, fh, indent=2)
    print(json.dumps(record, indent=2))

    if not passed:
        if previous:
            print("Checks failed. Going back to", previous)
            sm.update_endpoint(EndpointName=ENDPOINT, EndpointConfigName=previous)
            waiter.wait(EndpointName=ENDPOINT)
        sys.exit(1)
    print(f"DONE: version {version} is live and verified.")


if __name__ == "__main__":
    main()
