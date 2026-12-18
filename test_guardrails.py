"""Compliance checks, readability metrics and PII redaction."""

from __future__ import annotations

import pytest

from amplora.core.brand import BrandKit, ComplianceProfile, VoiceProfile
from amplora.guardrails import ComplianceChecker, Severity, analyse, redact
from amplora.guardrails.readability import count_syllables


def rules(report) -> set[str]:  # type: ignore[no-untyped-def]
    return {i.rule for i in report.issues}


def test_clean_copy_passes() -> None:
    report = ComplianceChecker().check("Learn SQL with live mentors. Book a call to find out more.", "social")
    assert report.passed and report.score == 100


def test_absolute_claims_flagged_unless_evidenced() -> None:
    assert "unsubstantiated_claim" in rules(ComplianceChecker().check("We are the best in the UK.", "ad"))
    evidenced = ComplianceChecker().check("Rated number one, according to the 2026 Learner Survey.", "ad")
    assert "unsubstantiated_claim" not in rules(evidenced)


def test_financial_promise_is_blocker() -> None:
    report = ComplianceChecker().check("Guaranteed returns, risk-free!", "ad")
    assert not report.passed
    assert any(i.severity is Severity.BLOCKER for i in report.issues)


def test_finance_sector_requires_risk_warning() -> None:
    brand = BrandKit(compliance=ComplianceProfile(regulated_sector="finance"))
    assert "risk_warning_missing" in rules(ComplianceChecker(brand).check("Invest with us today.", "ad"))
    assert "risk_warning_missing" not in rules(ComplianceChecker(brand).check("Invest today. Capital at risk.", "ad"))


def test_health_sector_escalates_health_claims() -> None:
    brand = BrandKit(compliance=ComplianceProfile(regulated_sector="health"))
    report = ComplianceChecker(brand).check("Our tea cures colds.", "social")
    assert not report.passed


def test_sponsored_content_needs_disclosure() -> None:
    assert not ComplianceChecker().check("Loving this gifted jacket!", "social").passed
    assert ComplianceChecker().check("#ad Loving this gifted jacket!", "social").passed
    assert not ComplianceChecker().check("Great jacket", "social", sponsored=True).passed


def test_email_requires_unsubscribe_and_address() -> None:
    brand = BrandKit(compliance=ComplianceProfile(company_address="Kestrel Data School, 1 Example Street"))
    report = ComplianceChecker(brand).check("Hello there, our spring cohort is open.", "email")
    assert {"email_unsubscribe", "email_sender_identity"} <= rules(report)
    ok = ComplianceChecker(brand).check(
        "Spring cohort open. Unsubscribe. Kestrel Data School, 1 Example Street", "email"
    )
    assert ok.passed


def test_sms_requires_stop() -> None:
    assert not ComplianceChecker().check("Sale ends Sunday", "sms").passed
    assert ComplianceChecker().check("Sale ends Sunday. Reply STOP to opt out", "sms").passed


def test_brand_voice_rules() -> None:
    brand = BrandKit(voice=VoiceProfile(banned_words=["ninja"], preferred_terms={"cheap": "affordable"}))
    report = ComplianceChecker(brand).check("Become a data ninja with our cheap course 🚀 NOW NOW NOW!!!!", "social")
    assert {"banned_word", "preferred_term", "emoji_off_brand", "exclamation"} <= rules(report)


def test_free_needs_qualifier() -> None:
    assert "free_without_terms" in rules(ComplianceChecker().check("Get a free month", "ad"))
    assert "free_without_terms" not in rules(ComplianceChecker().check("Get a free month. No card needed.", "ad"))


@pytest.mark.parametrize(("word", "expected"), [("cat", 1), ("table", 2), ("analytics", 4), ("marketing", 3)])
def test_syllables(word: str, expected: int) -> None:
    assert count_syllables(word) == expected


def test_readability_orders_texts() -> None:
    easy = analyse("The cat sat on the mat. It was warm. We had tea.")
    hard = analyse(
        "Notwithstanding considerable organisational heterogeneity, multidimensional "
        "operationalisation necessitates comprehensive methodological standardisation."
    )
    assert easy.flesch_reading_ease > hard.flesch_reading_ease
    assert easy.label in {"very easy", "plain English"}
    assert analyse("").words == 0


def test_passive_voice_detection() -> None:
    assert analyse("The report was written by the team.").passive_voice_hits == 1


def test_pii_redaction() -> None:
    text = (
        "Email jane.doe@example.co.uk or call +44 7700 900123. Card 4111 1111 1111 1111, "
        "order 1234567890123 stays. NI AB123456C. IP 192.168.0.1"
    )
    result = redact(text)
    assert "[EMAIL]" in result.text and "jane.doe" not in result.text
    assert "[PHONE]" in result.text
    assert "[CARD]" in result.text
    assert "1234567890123" in result.text  # fails Luhn, so untouched
    assert "[UK_NI]" in result.text
    assert "[IP]" in result.text
    assert result.redacted
