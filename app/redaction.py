"""Remove personal data from log lines before anything is sent to the foundation model."""
import re

# Order matters: specific patterns first, general numbers last.
PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("SECRET", re.compile(r"(?i)\b(?:password|passwd|pwd|token|secret|api[_-]?key|otp|pin)\s*[=:]\s*\S+")),
    ("SECRET", re.compile(r"(?i)\bbearer\s+\S+|\bAKIA[0-9A-Z]{16}\b")),
    ("NAME", re.compile(r"(?i:\b(?:customer|cust_?name|name|holder|beneficiary)\s*[=:]\s*)"
                        r"(?:\"[^\"]+\"|[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*)*)")),
    ("NAME", re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Dr)\.?\s+[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)*")),
    ("IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+94|0094|94|0)[ -]?7\d[ -]?\d{3}[ -]?\d{4}(?!\d)")),
    ("CARD", re.compile(r"(?<!\d)\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,7}(?!\d)")),
    ("NIC", re.compile(r"(?<!\d)\d{9}[VvXx]\b")),
    # New 12-digit NICs, account numbers and unspaced card numbers.
    ("NUMBER", re.compile(r"(?<!\d)\d{8,19}(?!\d)")),
]


def redact(text):
    """Return (clean text, how many of each type were removed)."""
    counts = {}
    for label, pattern in PATTERNS:
        text, n = pattern.subn(f"[{label}]", text)
        if n:
            counts[label] = counts.get(label, 0) + n
    return text, counts


def contains_personal_data(text):
    return bool(redact(text)[1])
