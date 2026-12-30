"""Create the base resources once, from your own computer. Sign in first with: aws login

python scripts/setup_aws.py GITHUB_OWNER/REPOSITORY
"""
import json
import subprocess
import sys
import urllib.request

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"
if len(sys.argv) != 2 or sys.argv[1].count("/") != 1:
    sys.exit(__doc__)
session = boto3.Session(region_name=REGION)
cfn = session.client("cloudformation")


def deploy(stack, template, *extra):
    ok = subprocess.run(["aws", "cloudformation", "deploy", "--region", REGION, "--stack-name", stack,
                         "--template-file", template, "--no-fail-on-empty-changeset", *extra]).returncode == 0
    if not ok:
        print(f"\n  STOPPED: {stack} failed. Reasons from AWS:")
        try:
            for e in cfn.describe_stack_events(StackName=stack)["StackEvents"][:40]:
                if "FAILED" in e["ResourceStatus"] and "cancelled" not in e.get("ResourceStatusReason", ""):
                    print("  -", e["LogicalResourceId"], ":", e.get("ResourceStatusReason", "")[:300])
        except ClientError as err:
            print("  -", err)
        sys.exit(1)


def github_subject(repo):
    """Repositories created after 15 July 2026 have ID numbers in their token subject."""
    with urllib.request.urlopen(f"https://api.github.com/repos/{repo}", timeout=20) as r:
        info = json.load(r)
    owner, name = info["full_name"].split("/")
    if info["created_at"] > "2026-07-15":
        return f"repo:{owner}@{info['owner']['id']}/{name}@{info['id']}"
    return f"repo:{owner}/{name}"


account = session.client("sts").get_caller_identity()["Account"]
print("1. GitHub repository")
try:
    subject = github_subject(sys.argv[1])
except OSError as err:
    sys.exit(f"  Cannot read the repository ({err}). It must exist and be public while you run this.")
print("  Found:", subject)

print("2. Base resources (about 2 minutes)")
has_oidc = any("token.actions.githubusercontent.com" in p["Arn"] for p in
               session.client("iam").list_open_id_connect_providers()["OpenIDConnectProviderList"])
ours = False
if has_oidc:
    try:
        cfn.describe_stack_resource(StackName="alert-triage-foundation", LogicalResourceId="OidcProvider")
        ours = True
    except ClientError:
        pass
deploy("alert-triage-foundation", "infra/foundation.yaml", "--capabilities", "CAPABILITY_NAMED_IAM",
       "--parameter-overrides", f"GitHubSubPrefix={subject}",
       f"CreateOidcProvider={'false' if has_oidc and not ours else 'true'}")

print("3. Bedrock guardrail")
deploy("alert-triage-guardrail", "infra/guardrail.yaml")

print(f"""
DONE. Now add ONE variable in GitHub:
  Settings > Secrets and variables > Actions > Variables tab > New repository variable
  Name:  AWS_ACCOUNT_ID
  Value: {account}""")
