"""Call the API. By default the request is signed with your AWS login.

python scripts/call_api.py actionable
python scripts/call_api.py actionable --unsigned     shows that the API refuses it (403)
"""
import argparse
import json
import os
import ssl
import urllib.error
import urllib.request

import boto3
import botocore
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Use the certificates that come with the AWS library. Windows can hold expired ones.
TLS = ssl.create_default_context(cafile=os.path.join(os.path.dirname(botocore.__file__), "cacert.pem"))

p = argparse.ArgumentParser()
p.add_argument("sample", help="file name in data/sample_requests, without .json")
p.add_argument("--unsigned", action="store_true")
a = p.parse_args()

session = boto3.Session()
stack = session.client("cloudformation").describe_stacks(StackName="alert-triage-app")["Stacks"][0]
url = next(o["OutputValue"] for o in stack["Outputs"] if o["OutputKey"] == "ApiUrl")
with open(f"{ROOT}/data/sample_requests/{a.sample}.json") as fh:
    body = fh.read()

request = AWSRequest(method="POST", url=url, data=body, headers={"content-type": "application/json"})
if not a.unsigned:
    SigV4Auth(session.get_credentials(), "execute-api", session.region_name).add_auth(request)
try:
    http = urllib.request.Request(url, body.encode(), dict(request.headers), method="POST")
    with urllib.request.urlopen(http, timeout=35, context=TLS) as r:
        print("HTTP", r.status)
        print(json.dumps(json.load(r), indent=2))
except urllib.error.HTTPError as err:
    print("HTTP", err.code, err.read().decode())
