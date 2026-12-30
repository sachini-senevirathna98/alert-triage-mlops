"""Check the foundation model's answer before anybody sees it."""
import json
import re

from redaction import contains_personal_data
from runbook import CAUSES, CHECKS

FIELDS = {"summary", "likely_cause", "evidence_lines", "check_ids", "handover_note"}
DANGEROUS = re.compile(
    r"(?i)rm\s+-|kill\s+-?\d|drop\s+(?:table|database)|truncate\s+table|delete\s+from|"
    r"shutdown\s+-|curl\s+\S+|wget\s+\S+|sudo\s|chmod\s|disable\s+(?:the\s+)?(?:firewall|authentication|security)|"
    r"https?://|<script")


class InvalidOutput(Exception):
    """The answer is not safe or not correct enough to use."""


def validate(text, log_lines, metrics):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        raise InvalidOutput("not_json")

    # 1. Structure
    if not isinstance(out, dict) or set(out) != FIELDS:
        raise InvalidOutput("wrong_fields")
    for key, limit in [("summary", 500), ("handover_note", 500)]:
        if not isinstance(out[key], str) or not 10 <= len(out[key]) <= limit:
            raise InvalidOutput(f"bad_{key}")

    # 2. Only allowed values
    if out["likely_cause"] not in CAUSES:
        raise InvalidOutput("unknown_cause")
    ids = out["check_ids"]
    if not isinstance(ids, list) or not 1 <= len(ids) <= 3 or any(
            not isinstance(i, str) or i not in CHECKS for i in ids):
        raise InvalidOutput("check_not_in_runbook")

    # 3. Grounded in the input: cited lines must exist, and so must any number it mentions
    lines = out["evidence_lines"]
    if not isinstance(lines, list) or not lines or any(
            type(i) is not int or not 1 <= i <= len(log_lines) for i in lines):
        raise InvalidOutput("evidence_not_in_logs")
    prose = out["summary"] + " " + out["handover_note"]
    known = set(re.findall(r"\d+(?:\.\d+)?", " ".join(log_lines) + " " + json.dumps(metrics)))
    known |= {str(i) for i in range(1, len(log_lines) + 1)}
    if any(n not in known for n in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", prose)):
        raise InvalidOutput("number_not_in_input")

    # 4. Safe to show
    if contains_personal_data(prose):
        raise InvalidOutput("personal_data_in_output")
    if DANGEROUS.search(prose):
        raise InvalidOutput("unsafe_instruction")
    return out
