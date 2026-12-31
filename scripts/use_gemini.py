"""Use the Google Gemini API as the foundation model. Run it once, from your own computer.

python scripts/use_gemini.py

It tests your key with the real prompt and checks, stores the key encrypted in AWS, and writes
config/foundation_model.json. The key is never written to a file or to GitHub.
"""
import getpass
import json
import os
import re
import ssl
import subprocess
import sys
import urllib.error

import boto3
import botocore
from botocore.exceptions import ClientError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, f"{ROOT}/app")
import foundation_model  # noqa: E402
from redaction import redact  # noqa: E402
from validation import InvalidOutput  # noqa: E402

# Use the certificates that come with the AWS library. Windows can hold expired ones.
ssl._create_default_https_context = lambda: ssl.create_default_context(
    cafile=os.path.join(os.path.dirname(botocore.__file__), "cacert.pem"))
KEY_NAME = "/alert-triage/gemini-key"
KEY_FORMAT = r"[A-Za-z0-9._-]{30,200}"
MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash"]
session = boto3.Session(region_name="us-east-1")

print("1. Bedrock guardrail")
use_guardrail = False
try:
    stack = session.client("cloudformation").describe_stacks(StackName="alert-triage-guardrail")["Stacks"][0]
    out = {o["OutputKey"]: o["OutputValue"] for o in stack["Outputs"]}
    r = session.client("bedrock-runtime").apply_guardrail(
        guardrailIdentifier=out["GuardrailId"], guardrailVersion=out["GuardrailVersion"], source="OUTPUT",
        content=[{"text": {"text": "The affected customer has NIC 199012345678."}}])
    use_guardrail = r["action"] == "GUARDRAIL_INTERVENED"
    print("   works, it blocked a made-up NIC" if use_guardrail else "   did not block the test text")
except ClientError as err:
    print("   not available:", err.response["Error"]["Message"][:200])

print("2. Gemini key")
key = getpass.getpass("   Copy your Google AI Studio key, then just press Enter here: ").strip()
if not re.fullmatch(KEY_FORMAT, key) and os.name == "nt":  # read what was copied, on Windows
    key = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                         capture_output=True, text=True).stdout.strip()
if not re.fullmatch(KEY_FORMAT, key):
    sys.exit(f"   STOPPED: what you copied does not look like a key ({len(key)} characters). "
             "Click the copy button next to the key in AI Studio and run this again.")
print(f"   Got a key with {len(key)} characters")
foundation_model._cache["gemini_key"] = key

print("3. Test with the real prompt")
with open(f"{ROOT}/data/sample_requests/actionable.json") as fh:
    body = json.load(fh)
lines = [redact(x)[0] for x in body["log_lines"]]
os.environ.update(FM_PROVIDER="gemini", GUARDRAIL_ID="")
chosen = None
for model in MODELS:
    os.environ["FM_MODEL_ID"] = model
    try:
        answer = foundation_model.summarise(None, body["service"], body["metrics"], lines)
        chosen = model
        break
    except urllib.error.HTTPError as err:
        print(f"   {model}: refused ({err.code}) {' '.join(err.read().decode(errors='replace').split())[:250]}")
    except (InvalidOutput, OSError, ValueError, KeyError) as err:
        print(f"   {model}: {type(err).__name__}: {err}")
if not chosen:
    sys.exit("   STOPPED: no model gave a valid answer. Send the lines above.")
print(f"   {chosen}: answered, and the answer passed every check")
print(json.dumps(answer, indent=2))

session.client("ssm").put_parameter(Name=KEY_NAME, Value=key, Type="SecureString", Overwrite=True)
with open(f"{ROOT}/config/foundation_model.json", "w") as fh:
    json.dump({"provider": "gemini", "model": chosen, "use_bedrock_guardrail": use_guardrail}, fh, indent=2)
print("\nDONE. The key is stored encrypted in AWS. Now push config/foundation_model.json and run workflow 4.")
