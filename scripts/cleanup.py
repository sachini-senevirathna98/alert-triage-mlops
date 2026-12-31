"""Delete everything this project created. Run it only after saving your evidence."""
import boto3
from botocore.exceptions import ClientError

if input("Delete ALL alert-triage resources in this account? Type yes: ") != "yes":
    raise SystemExit("Nothing was deleted.")
session = boto3.Session(region_name="us-east-1")
cfn = session.client("cloudformation")
account = session.client("sts").get_caller_identity()["Account"]

for what, call in [
        ("model function", lambda: session.client("lambda").delete_function(FunctionName="alert-triage-model")),
        ("files in the bucket", lambda: session.resource("s3").Bucket(
            f"alert-triage-{account}-us-east-1").object_versions.all().delete()),
        ("stored Gemini key", lambda: session.client("ssm").delete_parameter(Name="/alert-triage/gemini-key"))]:
    try:
        call()
        print("  deleted", what)
    except ClientError as err:
        print("  skipped", what, "-", err.response["Error"]["Message"][:100])
for stack in ["alert-triage-app", "alert-triage-pipeline", "alert-triage-guardrail", "alert-triage-foundation"]:
    print("  deleting stack", stack, "...")
    cfn.delete_stack(StackName=stack)
    cfn.get_waiter("stack_delete_complete").wait(StackName=stack)
print("Finished. Check Lambda, S3 and CloudFormation in the AWS console (us-east-1).")
