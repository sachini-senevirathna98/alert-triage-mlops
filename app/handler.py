"""Alert triage API: ML decision -> redaction -> foundation model summary -> validation.

Rule for every failure: tell the engineer, use a safe answer, never hide an alert.
"""
import json
import logging
import os
import re

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from foundation_model import summarise
from redaction import contains_personal_data, redact
from runbook import CHECKS
from validation import InvalidOutput

log = logging.getLogger()
log.setLevel(logging.INFO)

FEATURES = {  # name: (lowest, highest) accepted value
    "service_tier": (1, 3), "batch_window": (0, 1), "change_window": (0, 1),
    "error_rate": (0, 1), "p95_latency_ms": (0, 600000), "cpu_pct": (0, 100),
    "gc_pause_ms": (0, 600000), "thread_pool_pct": (0, 100), "queue_depth": (0, 10000000),
    "log_anomaly_score": (0, 1), "txn_volume_ratio": (0, 100),
}
# Short timeouts: everything must finish inside the 29-second limit of the Lambda function.
_clients = {}


def client(name):
    """AWS clients. "guardrail" is Bedrock with a shorter limit, for quick text checks."""
    if name not in _clients:
        service, seconds, attempts = {
            "lambda": ("lambda", 12, 1), "bedrock-runtime": ("bedrock-runtime", 6, 2),
            "guardrail": ("bedrock-runtime", 3, 1), "ssm": ("ssm", 2, 1)}[name]
        _clients[name] = boto3.client(service, config=Config(
            connect_timeout=1, read_timeout=seconds,
            retries={"total_max_attempts": attempts, "mode": "standard"}))
    return _clients[name]


def check_input(body):
    if not isinstance(body, dict):
        raise ValueError("Body must be a JSON object")
    for key in ("alert_id", "service"):
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{1,39}", str(body.get(key, ""))):
            raise ValueError(f"{key} is missing or not valid")
    metrics = body.get("metrics")
    if not isinstance(metrics, dict) or set(metrics) != set(FEATURES):
        raise ValueError(f"metrics must contain exactly: {sorted(FEATURES)}")
    for name, (low, high) in FEATURES.items():
        v = metrics[name]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
            raise ValueError(f"{name} must be a number from {low} to {high}")
    lines = body.get("log_lines")
    if not isinstance(lines, list) or not 1 <= len(lines) <= 20 or any(
            not isinstance(x, str) or len(x) > 500 for x in lines):
        raise ValueError("log_lines must be 1 to 20 strings of up to 500 characters")


def classify(metrics):
    r = client("lambda").invoke(FunctionName=os.environ["ML_FUNCTION"], Qualifier="live",
                                Payload=json.dumps(metrics).encode())
    result = json.loads(r["Payload"].read())
    if "FunctionError" in r:
        raise RuntimeError("the ML model returned an error")
    return {"actionable": bool(result["actionable"]), "probability": float(result["probability"]),
            "model_version": result["model_version"]}


def template_summary(service, metrics):
    """Used when the foundation model is unavailable or its answer was rejected."""
    return {
        "summary": (f"{service} raised an alert. Error rate {metrics['error_rate']:.1%}, "
                    f"p95 latency {metrics['p95_latency_ms']:.0f} ms, thread pool "
                    f"{metrics['thread_pool_pct']:.0f}%, queue depth {metrics['queue_depth']:.0f}."),
        "likely_cause": "unknown", "evidence_lines": [], "check_ids": ["CHK_LOGS"],
        "handover_note": "Automatic summary was not available. Review the logs manually."}


def reply(status, body):
    return {"statusCode": status, "headers": {"content-type": "application/json"},
            "body": json.dumps(body)}


def handler(event, context):
    try:
        body = json.loads(event.get("body") or "")
        check_input(body)
    except ValueError as err:  # JSONDecodeError is also a ValueError
        return reply(400, {"error": str(err)})

    service, metrics = body["service"], body["metrics"]
    result = {"alert_id": body["alert_id"], "service": service, "ml_status": "ok"}

    # 1. ML decision. If the model is down, treat the alert as real (fail safe).
    try:
        result.update(classify(metrics))
    except (BotoCoreError, ClientError, KeyError, RuntimeError, TypeError, ValueError) as err:
        log.error("ml_failure type=%s", type(err).__name__)
        result.update(ml_status="unavailable", actionable=True, probability=None, model_version=None)

    if not result["actionable"]:
        result.update(route="log_only", summary_source="not_needed", redactions={})
    else:
        result["route"] = "page_on_call"

        # 2. Remove personal data, then check again before the call.
        cleaned = [redact(x) for x in body["log_lines"]]
        clean_lines = [c[0] for c in cleaned]
        counts = {}
        for _, found in cleaned:
            for k, n in found.items():
                counts[k] = counts.get(k, 0) + n
        result["redactions"] = counts

        # 3. Foundation model, with a safe fallback for every kind of failure.
        try:
            if any(contains_personal_data(x) for x in clean_lines):
                raise InvalidOutput("redaction_incomplete")
            triage = summarise(client, service, metrics, clean_lines)
            result.update(summary_source="foundation_model", fallback_reason=None)
        except InvalidOutput as err:
            triage = template_summary(service, metrics)
            result.update(summary_source="template", fallback_reason=f"rejected:{err}")
        # OSError covers network errors, timeouts and HTTP errors from the Gemini API.
        except (BotoCoreError, ClientError, OSError, ValueError, KeyError) as err:
            triage = template_summary(service, metrics)
            result.update(summary_source="template",
                          fallback_reason=f"unavailable:{type(err).__name__}")
        triage["recommended_checks"] = [CHECKS[i] for i in triage.pop("check_ids")]
        result["triage"] = triage

    # Log only status values. Log lines and summaries are never written here.
    log.info(json.dumps({k: result.get(k) for k in (
        "alert_id", "ml_status", "model_version", "route", "summary_source",
        "fallback_reason", "redactions")}))
    return reply(200, result)
