"""Tests for automated PII redaction edge cases and 10-digit BBL preservation."""

from __future__ import annotations

from app.security.pii_redactor import redact_text, sanitize_record


def test_redacts_names_phones_apts_and_emails_while_preserving_bbl() -> None:
    raw = (
        "Tenant Maria Morales in Apt 4B called from (718) 555-0142 "
        "(mmorales@example.org) regarding no heat at BBL 5005120045."
    )
    result = redact_text(raw)
    assert result.redactions_applied == 4
    assert "Maria Morales" not in result.text
    assert "Apt 4B" not in result.text
    assert "718" not in result.text
    assert "mmorales@example.org" not in result.text
    assert "5005120045" in result.text
    assert "[REDACTED_NAME]" in result.text
    assert "[REDACTED_UNIT]" in result.text
    assert "[REDACTED_PHONE]" in result.text
    assert "[REDACTED_EMAIL]" in result.text


def test_labeled_bare_10_digit_phone_redacted_but_bare_bbl_preserved() -> None:
    raw = "Callback: 9175550198 for boiler outage at building BBL 5001880021."
    result = redact_text(raw)
    assert "9175550198" not in result.text
    assert "5001880021" in result.text


def test_structured_record_sanitization_protects_sensitive_keys_and_preserves_ids() -> None:
    record = {
        "unique_key": "NYC311-2026100001",
        "bbl": "5005120045",
        "tenant_name": "David Chen",
        "phone_number": "347-555-0177",
        "apartment_number": "Unit 2A",
        "resolution_notes": "Contact: Sofia Patel, Apartment #6C, spatel@si.org, +1 917.555.0123",
    }
    sanitized, count = sanitize_record(record)
    assert sanitized["bbl"] == "5005120045"
    assert sanitized["unique_key"] == "NYC311-2026100001"
    assert sanitized["tenant_name"] == "[REDACTED_PII]"
    assert sanitized["phone_number"] == "[REDACTED_PII]"
    assert sanitized["apartment_number"] == "[REDACTED_PII]"
    assert "Sofia Patel" not in sanitized["resolution_notes"]
    assert "6C" not in sanitized["resolution_notes"]
    assert "spatel@si.org" not in sanitized["resolution_notes"]
    assert "917.555.0123" not in sanitized["resolution_notes"]
    assert count >= 7
