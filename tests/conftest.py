import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for folder in ("app", "ml", "ml/src", "scripts"):
    sys.path.insert(0, os.path.join(ROOT, folder))
os.environ.update(AWS_DEFAULT_REGION="us-east-1", AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test",
                  ENDPOINT_NAME="alert-triage", FM_MODEL_ID="test-model",
                  ARTIFACT_BUCKET="test-bucket",
                  GUARDRAIL_ID="test-guardrail", GUARDRAIL_VERSION="1")
os.environ.pop("AWS_PROFILE", None)
