"""Automated PII redaction engine preserving NYC 10-digit BBL building identifiers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


# Email addresses
_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

# Formatted US/NYC phone numbers: (718) 555-0142, 917-555-0198, +1 347.555.0177, 212 555 0100.
# Intentionally requires separators or country-code prefix so bare 10-digit NYC BBLs
# (e.g., 5005120045) are NEVER mistaken for phone numbers.
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\d)"
)

# Explicit phone label followed by 10 bare digits (e.g. "phone: 7185550142", "tel 9175550198")
_LABELED_PHONE_RE = re.compile(
    r"\b(phone|tel|cell|mobile|callback|call\s+back)\s*[:#-]?\s*(\+?1?\d{10})\b",
    re.IGNORECASE,
)

# Apartment / unit / floor identifiers
_APT_RE = re.compile(
    r"\b(?:apt\.?|apartment|unit|suite|ste\.?|rm\.?|room|fl\.?|floor)\s*#?\s*[A-Za-z0-9-]{1,6}\b",
    re.IGNORECASE,
)

# Contextual tenant/resident/caller names (2-3 capitalized words after civic intake cues)
_TENANT_NAME_RE = re.compile(
    r"\b((?:[Tt]enant|[Rr]esident|[Cc]aller|[Cc]ontact|[Cc]omplainant|[Oo]ccupied\s+by|[Rr]eported\s+by))\s*[:,-]?\s+"
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z'-]+){1,2})\b"
)

# Explicit field names that should always be redacted if present in unstructured records
_SENSITIVE_KEY_NAMES = frozenset(
    {
        "tenant_name",
        "resident_name",
        "caller_name",
        "contact_name",
        "phone",
        "phone_number",
        "email",
        "email_address",
        "apartment",
        "apartment_number",
        "unit_number",
    }
)

_PRESERVED_KEY_NAMES = frozenset({"bbl", "unique_key", "violation_id", "observation_id"})


@dataclass
class RedactionResult:
    """Result of redacting a text string or structured record."""

    text: str
    redactions_applied: int


def redact_text(text: str) -> RedactionResult:
    """Strip emails, phone numbers, apartment numbers, and tenant names while preserving BBLs."""
    if not text:
        return RedactionResult(text=text, redactions_applied=0)

    count = 0
    out = text

    def _sub_count(pattern: re.Pattern[str], replacement: str, target: str) -> tuple[str, int]:
        replaced, n = pattern.subn(replacement, target)
        return replaced, n

    out, n = _sub_count(_EMAIL_RE, "[REDACTED_EMAIL]", out)
    count += n

    out, n = _sub_count(_PHONE_RE, "[REDACTED_PHONE]", out)
    count += n

    out, n = _sub_count(_LABELED_PHONE_RE, r"\1: [REDACTED_PHONE]", out)
    count += n

    out, n = _sub_count(_APT_RE, "[REDACTED_UNIT]", out)
    count += n

    out, n = _sub_count(_TENANT_NAME_RE, r"\1 [REDACTED_NAME]", out)
    count += n

    return RedactionResult(text=out, redactions_applied=count)


def sanitize_record(record: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Sanitize all string fields in a dict record while preserving BBL and primary IDs."""
    sanitized: dict[str, Any] = {}
    total_redactions = 0

    for key, value in record.items():
        lower_key = key.lower()
        if lower_key in _PRESERVED_KEY_NAMES:
            sanitized[key] = value
            continue
        if lower_key in _SENSITIVE_KEY_NAMES:
            if value not in (None, ""):
                sanitized[key] = "[REDACTED_PII]"
                total_redactions += 1
            else:
                sanitized[key] = ""
            continue
        if isinstance(value, str):
            res = redact_text(value)
            sanitized[key] = res.text
            total_redactions += res.redactions_applied
        elif isinstance(value, dict):
            nested, n = sanitize_record(value)
            sanitized[key] = nested
            total_redactions += n
        else:
            sanitized[key] = value

    return sanitized, total_redactions


def sanitize_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Batch-sanitize a list of records and return total redactions applied."""
    cleaned: list[dict[str, Any]] = []
    total = 0
    for rec in records:
        item, n = sanitize_record(rec)
        cleaned.append(item)
        total += n
    return cleaned, total
