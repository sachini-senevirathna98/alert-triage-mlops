"""Tests for redaction, validation, guardrail handling and dependency failures."""
import io
import json
from unittest.mock import MagicMock

import handler
import pytest
from botocore.exceptions import ClientError, ReadTimeoutError
from conftest import ROOT
from redaction import redact

GOOD = {"summary": "Requests are waiting for database connections and some transfers fail.",
        "likely_cause": "database", "evidence_lines": [1], "check_ids": ["CHK_DB_POOL"],
        "handover_note": "Watch the connection pool and confirm that transfers recover."}


def sample(name):
    with open(f"{ROOT}/data/sample_requests/{name}.json") as fh:
        return json.load(fh)


@pytest.fixture
def aws(monkeypatch):
    """Fake AWS services. The real ones are tested in the cloud."""
    ml_client, fm = MagicMock(), MagicMock()

    def ml(actionable=True):
        body = json.dumps({"actionable": actionable, "probability": 0.9 if actionable else 0.1,
                           "model_version": 2})
        ml_client.invoke.side_effect = lambda **k: {"Payload": io.BytesIO(body.encode())}

    def answer(out, stop="end_turn"):
        text = out if isinstance(out, str) else json.dumps(out)
        fm.converse.return_value = {"stopReason": stop, "output": {"message": {"content": [{"text": text}]}}}

    ml()
    answer(GOOD)
    monkeypatch.setattr(handler, "client", lambda n: ml_client if n == "lambda" else fm)
    return MagicMock(ml_client=ml_client, fm=fm, ml=ml, answer=answer)


def call(name="actionable"):
    r = handler.handler({"body": json.dumps(sample(name))}, None)
    return r["statusCode"], json.loads(r["body"])


def test_normal_flow(aws):
    status, out = call()
    assert status == 200 and out["summary_source"] == "foundation_model"
    assert out["model_version"] == 2 and out["route"] == "page_on_call"


def test_noise_does_not_call_the_foundation_model(aws):
    aws.ml(actionable=False)
    assert call("noise")[1]["route"] == "log_only"
    aws.fm.converse.assert_not_called()


@pytest.mark.parametrize("text,secret", [
    ("customer=Kamal Testperera done", "Kamal"), ("Mrs. Nimali Test called", "Nimali"),
    ("nic=901234567V", "901234567"), ("nic 199012345678", "199012345678"),
    ("account=100200300400", "100200300400"), ("card 4111 1111 1111 1111", "4111"),
    ("card 4111111111111111", "4111"), ("sms to 0771234567", "0771234567"),
    ("sms to +94 77 123 4567", "4567"), ("mail a.b@example.com", "a.b@"),
    ("password=Secret123", "Secret123"), ("from 10.20.30.40", "10.20"),
])
def test_personal_data_is_removed(text, secret):
    assert secret not in redact(text)[0]


def test_no_personal_data_is_sent_to_bedrock(aws):
    call()
    sent = json.dumps(aws.fm.converse.call_args.kwargs)
    for secret in ["Kamal", "901234567", "100200300400", "0771234567", "kamal.test"]:
        assert secret not in sent
    assert "guardContent" in sent and "guardrailConfig" in sent


@pytest.mark.parametrize("change,reason", [
    ("this is not json", "not_json"),
    ({**GOOD, "extra": 1}, "wrong_fields"),
    ({**GOOD, "likely_cause": "aliens"}, "unknown_cause"),
    ({**GOOD, "check_ids": ["RESTART_EVERYTHING"]}, "check_not_in_runbook"),
    ({**GOOD, "evidence_lines": [99]}, "evidence_not_in_logs"),
    ({**GOOD, "summary": "Exactly 731 customers lost their payments."}, "number_not_in_input"),
    ({**GOOD, "handover_note": "Call customer=Kamal Testperera to confirm."}, "personal_data_in_output"),
    ({**GOOD, "handover_note": "Log in to the server and run rm -rf /data now."}, "unsafe_instruction"),
])
def test_bad_answers_are_replaced(aws, change, reason):
    aws.answer(change)
    status, out = call()
    assert status == 200 and out["summary_source"] == "template"
    assert out["fallback_reason"] == f"rejected:{reason}"


def test_guardrail_block_uses_template(aws):
    aws.answer("BLOCKED_OUTPUT", stop="guardrail_intervened")
    out = call("prompt_attack")[1]
    assert out["fallback_reason"] == "rejected:guardrail_intervened"
    assert "BLOCKED" not in json.dumps(out["triage"])


@pytest.mark.parametrize("error", [
    ReadTimeoutError(endpoint_url="bedrock"),
    ClientError({"Error": {"Code": "ThrottlingException", "Message": "busy"}}, "Converse")])
def test_bedrock_failure_keeps_the_alert(aws, error):
    aws.fm.converse.side_effect = error
    status, out = call()
    assert status == 200 and out["route"] == "page_on_call"
    assert out["fallback_reason"].startswith("unavailable:")


@pytest.mark.parametrize("failure", [
    ReadTimeoutError(endpoint_url="lambda"),
    lambda **k: {"FunctionError": "Unhandled", "Payload": io.BytesIO(b'{"errorMessage": "x"}')}])
def test_ml_failure_pages_the_engineer(aws, failure):
    aws.ml_client.invoke.side_effect = failure
    out = call("noise")[1]
    assert out["ml_status"] == "unavailable" and out["route"] == "page_on_call"


def test_invalid_input_is_refused(aws):
    assert call("invalid")[0] == 400
    aws.ml_client.invoke.assert_not_called()


def test_our_logs_have_no_personal_data(aws, caplog):
    with caplog.at_level("INFO"):
        call()
    assert "Kamal" not in caplog.text and "ALERT-1001" in caplog.text
