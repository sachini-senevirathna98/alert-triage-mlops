"""Show the registered model versions, and approve one after checking its metrics.

python scripts/approve_model.py              list versions with their metrics
python scripts/approve_model.py --version 1 --reason "Metrics checked against the gate"
"""
import argparse

import boto3

p = argparse.ArgumentParser()
p.add_argument("--version", type=int)
p.add_argument("--reason")
a = p.parse_args()
if a.version and not a.reason:
    p.error("give a --reason, because the registry keeps it as the approval record")

sm = boto3.client("sagemaker")
for item in sm.list_model_packages(ModelPackageGroupName="alert-triage", SortBy="CreationTime",
                                   SortOrder="Ascending")["ModelPackageSummaryList"]:
    if item["ModelPackageVersion"] == a.version:
        sm.update_model_package(ModelPackageArn=item["ModelPackageArn"],
                                ModelApprovalStatus="Approved", ApprovalDescription=a.reason)
    d = sm.describe_model_package(ModelPackageName=item["ModelPackageArn"])
    print(f"Version {d['ModelPackageVersion']}: {d['ModelApprovalStatus']}  {d.get('ApprovalDescription', '')}")
    for key, value in sorted(d.get("CustomerMetadataProperties", {}).items()):
        print(f"    {key:<20}{value}")
