"""Show the model registry, and approve a version after checking its metrics.

python scripts/approve_model.py
python scripts/approve_model.py --version 1 --reason "Metrics checked against the gate"
"""
import argparse
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError
from registry import TABLE, all_versions

p = argparse.ArgumentParser()
p.add_argument("--version", type=int)
p.add_argument("--reason")
a = p.parse_args()
if a.version and not a.reason:
    p.error("give a --reason, because the registry keeps it as the approval record")

if a.version:
    try:
        boto3.resource("dynamodb").Table(TABLE).update_item(
            Key={"version": a.version},
            UpdateExpression="SET #s = :approved, approved_by = :who, approved_at = :when, approval_reason = :why",
            ConditionExpression="#s = :pending",  # only a pending version can be approved
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":approved": "Approved", ":pending": "PendingManualApproval", ":why": a.reason,
                ":who": boto3.client("sts").get_caller_identity()["Arn"].split(":", 5)[-1],
                ":when": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    except ClientError as err:
        if err.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        raise SystemExit(f"Version {a.version} does not exist or is not waiting for approval.")

for i in all_versions():
    print(f"\nVersion {i['version']}: {i['status']}")
    print("   metrics:", ", ".join(f"{k} {v}" for k, v in sorted(i["metrics"].items())))
    print(f"   run: {i['pipeline_run']}   commit: {i['git_commit']}   sha256: {i['model_sha256'][:12]}")
    if "approved_by" in i:
        print(f"   approved by {i['approved_by']} at {i['approved_at']}: {i['approval_reason']}")
