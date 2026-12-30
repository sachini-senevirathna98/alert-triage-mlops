"""Simulate a foundation model outage by giving the API a model ID that does not exist.

python scripts/fm_outage.py on     then call the API and see the template fallback
python scripts/fm_outage.py off    put the real model back
"""
import sys

import boto3

FAKE = "not-a-real-model"
if sys.argv[1:] not in (["on"], ["off"]):
    sys.exit(__doc__)
fn = boto3.client("lambda")
env = fn.get_function_configuration(FunctionName="alert-triage-api")["Environment"]["Variables"]
if sys.argv[1] == "on" and env["FM_MODEL_ID"] != FAKE:
    env.update(REAL_MODEL_ID=env["FM_MODEL_ID"], FM_MODEL_ID=FAKE)
elif sys.argv[1] == "off" and "REAL_MODEL_ID" in env:
    env["FM_MODEL_ID"] = env.pop("REAL_MODEL_ID")
fn.update_function_configuration(FunctionName="alert-triage-api", Environment={"Variables": env})
fn.get_waiter("function_updated_v2").wait(FunctionName="alert-triage-api")
print("Foundation model outage is", sys.argv[1].upper(), "- model ID:", env["FM_MODEL_ID"])
