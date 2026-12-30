"""Delete everything this project created. Run it only after saving your evidence."""
import boto3
from botocore.exceptions import ClientError

if input("Delete ALL alert-triage resources in this account? Type yes: ") != "yes":
    raise SystemExit("Nothing was deleted.")
session = boto3.Session(region_name="us-east-1")
sm, cfn = session.client("sagemaker"), session.client("cloudformation")
account = session.client("sts").get_caller_identity()["Account"]


def attempt(what, call, **kwargs):
    try:
        call(**kwargs)
        print("  deleted", what)
    except ClientError as err:
        print("  skipped", what, "-", err.response["Error"]["Message"][:100])


attempt("endpoint", sm.delete_endpoint, EndpointName="alert-triage")
for c in sm.list_endpoint_configs(NameContains="alert-triage-v", MaxResults=100)["EndpointConfigs"]:
    attempt(c["EndpointConfigName"], sm.delete_endpoint_config, EndpointConfigName=c["EndpointConfigName"])
for m in sm.list_models(NameContains="alert-triage-v", MaxResults=100)["Models"]:
    attempt(m["ModelName"], sm.delete_model, ModelName=m["ModelName"])
try:
    for m in sm.list_model_packages(ModelPackageGroupName="alert-triage", MaxResults=100)["ModelPackageSummaryList"]:
        attempt("model version", sm.delete_model_package, ModelPackageName=m["ModelPackageArn"])
except ClientError:
    pass
try:
    session.resource("s3").Bucket(f"sagemaker-alert-triage-{account}-us-east-1").objects.all().delete()
    print("  emptied the bucket")
except ClientError as err:
    print("  skipped the bucket -", err)
for stack in ["alert-triage-app", "alert-triage-pipeline", "alert-triage-guardrail", "alert-triage-foundation"]:
    print("  deleting stack", stack, "...")
    cfn.delete_stack(StackName=stack)
    cfn.get_waiter("stack_delete_complete").wait(StackName=stack)
print("Finished. Also check SageMaker, Lambda and CloudFormation in the AWS console.")
