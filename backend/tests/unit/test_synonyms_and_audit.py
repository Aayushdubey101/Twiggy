"""Unit tests for Hindi-English dish synonyms and PII-safe audit log sanitization."""

from twiggy.modules.genie.audit_log_service import sanitize_tool_args
from twiggy.modules.search.spell_corrector import normalize_search_query


def test_hindi_english_synonyms_and_typos_normalize() -> None:
    assert normalize_search_query("rasgule") == "rasgulla"
    assert normalize_search_query("briyani") == "biryani"
    assert normalize_search_query("chole bhatura") == "chole bhature"
    assert normalize_search_query("golgappa") == "pani puri"
    assert normalize_search_query("meetha") == "desserts"
    assert normalize_search_query("thanda") == "beverages"
    assert normalize_search_query("Paneer Tikka") == "Paneer Tikka"


def test_sanitize_tool_args_masks_sensitive_fields() -> None:
    sanitized = sanitize_tool_args(
        {
            "city": "Prayagraj",
            "delivery_address": "12 Civil Lines, Prayagraj",
            "phone": "9876543210",
            "token": "secret-jwt",
        }
    )
    assert sanitized["city"] == "Prayagraj"
    assert sanitized["delivery_address"] == "***REDACTED***"
    assert sanitized["phone"] == "***REDACTED***"
    assert sanitized["token"] == "***REDACTED***"
