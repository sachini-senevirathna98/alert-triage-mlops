"""Deploy an APPROVED model version. It is tested first, and only then made live.

python scripts/deploy_model.py                 newest approved version
python scripts/deploy_model.py --version 1     a chosen version (this is also the rollback)
python scripts/deploy_model.py --verify-only   show and test what is live now
"""
import argparse
import json
import os
import sys

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from registry import all_versions, find_approved

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUNCTION, LIVE = "alert-triage-model", "live"


def smoke_test(client, qualifier, model_version):
    """Send two known cases. Check the answers and the version that replied."""
    for name, expected in [("actionable", True), ("noise", False)]:
        with open(f"{ROOT}/data/sample_requests/{name}.json") as fh:
            metrics = json.load(fh)["metrics"]
        r = client.invoke(FunctionName=FUNCTION, Qualifier=qualifier, Payload=json.dumps(metrics).encode())
        answer = json.loads(r["Payload"].read())
        ok = ("FunctionError" not in r and answer["actionable"] == expected
              and answer["model_version"] == model_version)
        print(f"  {name:<12}{'OK   ' if ok else 'WRONG'} {answer}")
        if not ok:
            return False
    return True


def live_state(client):
    alias = client.get_alias(FunctionName=FUNCTION, Name=LIVE)
    settings = client.get_function_configuration(FunctionName=FUNCTION, Qualifier=LIVE)["Environment"]["Variables"]
    return {"live_function_version": alias["FunctionVersion"], "model_version": int(settings["MODEL_VERSION"]),
            "model_sha256": settings["MODEL_SHA256"], "model_uri": settings["MODEL_URI"]}


def publish(client, item):
    """Create a new fixed function version for this model. It is not live yet."""
    account = boto3.client("sts").get_caller_identity()["Account"]
    settings = {
        "Role": f"arn:aws:iam::{account}:role/alert-triage-model", "MemorySize": 2048, "Timeout": 60,
        "ImageConfig": {"Command": ["model_server.handler"]},
        "Environment": {"Variables": {"MODEL_VERSION": str(item["version"]), "MODEL_URI": item["model_uri"],
                                      "MODEL_SHA256": item["model_sha256"]}}}
    try:
        client.get_function(FunctionName=FUNCTION)
    except client.exceptions.ResourceNotFoundException:
        client.create_function(FunctionName=FUNCTION, PackageType="Image",
                               Code={"ImageUri": item["image_uri"]}, **settings)
        client.get_waiter("function_active_v2").wait(FunctionName=FUNCTION)
    else:
        client.update_function_code(FunctionName=FUNCTION, ImageUri=item["image_uri"])
        client.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)
        client.update_function_configuration(FunctionName=FUNCTION, **settings)
        client.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)
    number = client.publish_version(FunctionName=FUNCTION, Description=f"model version {item['version']}")["Version"]
    client.get_waiter("published_version_active").wait(FunctionName=FUNCTION, Qualifier=number)
    return number


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--version", type=int)
    p.add_argument("--verify-only", action="store_true")
    a = p.parse_args()
    client = boto3.client("lambda", config=Config(read_timeout=90, retries={"total_max_attempts": 2}))

    if a.verify_only:
        state = live_state(client)
        print(json.dumps(state, indent=2))
        sys.exit(0 if smoke_test(client, LIVE, state["model_version"]) else 1)

    item = find_approved(all_versions(), a.version)
    version = int(item["version"])
    print(f"Deploying model version {version}, approved by {item['approved_by']}")
    number = publish(client, item)

    print(f"Testing function version {number} before it goes live")
    if not smoke_test(client, number, version):
        sys.exit("STOPPED: the tests failed. The live version was not changed.")

    previous = None
    try:
        previous = client.get_alias(FunctionName=FUNCTION, Name=LIVE)["FunctionVersion"]
        client.update_alias(FunctionName=FUNCTION, Name=LIVE, FunctionVersion=number)
    except ClientError as err:
        if err.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        client.create_alias(FunctionName=FUNCTION, Name=LIVE, FunctionVersion=number)

    state = live_state(client)
    passed = state["model_version"] == version and state["model_sha256"] == item["model_sha256"]
    print("Testing the live version")
    passed = passed and smoke_test(client, LIVE, version)
    record = {"passed": passed, "previous_function_version": previous, **state}
    with open("deployment_record.json", "w") as fh:
        json.dump(record, fh, indent=2)
    print(json.dumps(record, indent=2))
    if not passed:
        if previous:
            client.update_alias(FunctionName=FUNCTION, Name=LIVE, FunctionVersion=previous)
            print("Checks failed. The previous version is live again.")
        sys.exit(1)
    print(f"DONE: model version {version} is live and verified.")


if __name__ == "__main__":
    main()
