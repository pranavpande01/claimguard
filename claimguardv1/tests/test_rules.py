"""Tests for the rule engine."""

import pytest
from datetime import date

from src.claimguard.core.models import (
    Claim, ClaimLine, Provider, Patient, RiskLevel, AnomalyType
)
from src.claimguard.core.rules import RuleEngine


@pytest.fixture
def sample_patient():
    return Patient(
        member_id="TEST-001",
        first_name="Test",
        last_name="Patient",
        date_of_birth=date(1980, 1, 1),
        gender="M",
    )


@pytest.fixture
def sample_provider():
    return Provider(
        npi="1234567890",
        name="Dr. Test",
        specialty="Internal Medicine",
    )


@pytest.fixture
def rule_engine():
    return RuleEngine()


class TestExcessiveCharges:
    """Test excessive charges detection."""

    def test_detects_excessive_charges(self, sample_patient, sample_provider, rule_engine):
        """Should detect when charges exceed 3x allowed amount."""
        claim = Claim(
            claim_id="TEST-001",
            patient=sample_patient,
            provider=sample_provider,
            service_date=date(2024, 1, 1),
            submission_date=date(2024, 1, 5),
            lines=[
                ClaimLine(
                    line_number=1,
                    cpt_code="99214",
                    cpt_description="Office visit",
                    icd10_codes=["J06.9"],
                    units=1,
                    charged_amount=500.00,  # 4x allowed
                    allowed_amount=125.00,
                ),
            ],
            total_charged=500.00,
        )

        findings = rule_engine.audit(claim)

        assert len(findings) >= 1
        excessive = [f for f in findings if f.anomaly_type == AnomalyType.EXCESSIVE_CHARGES]
        assert len(excessive) == 1
        assert 1 in excessive[0].affected_lines

    def test_no_false_positive_for_normal_charges(self, sample_patient, sample_provider, rule_engine):
        """Should not flag normal charge ratios."""
        claim = Claim(
            claim_id="TEST-002",
            patient=sample_patient,
            provider=sample_provider,
            service_date=date(2024, 1, 1),
            submission_date=date(2024, 1, 5),
            lines=[
                ClaimLine(
                    line_number=1,
                    cpt_code="99214",
                    cpt_description="Office visit",
                    icd10_codes=["J06.9"],
                    units=1,
                    charged_amount=185.00,  # ~1.5x allowed
                    allowed_amount=125.00,
                ),
            ],
            total_charged=185.00,
        )

        findings = rule_engine.audit(claim)

        excessive = [f for f in findings if f.anomaly_type == AnomalyType.EXCESSIVE_CHARGES]
        assert len(excessive) == 0


class TestUnbundling:
    """Test unbundling detection."""

    def test_detects_unbundled_procedures(self, sample_patient, sample_provider, rule_engine):
        """Should detect separately billed bundled procedures."""
        claim = Claim(
            claim_id="TEST-003",
            patient=sample_patient,
            provider=sample_provider,
            service_date=date(2024, 1, 1),
            submission_date=date(2024, 1, 5),
            lines=[
                ClaimLine(
                    line_number=1,
                    cpt_code="99213",
                    cpt_description="Office visit",
                    icd10_codes=["J06.9"],
                    units=1,
                    charged_amount=150.00,
                    allowed_amount=100.00,
                ),
                ClaimLine(
                    line_number=2,
                    cpt_code="36415",  # Venipuncture - should be bundled
                    cpt_description="Venipuncture",
                    icd10_codes=["J06.9"],
                    units=1,
                    charged_amount=35.00,
                    allowed_amount=15.00,
                ),
            ],
            total_charged=185.00,
        )

        findings = rule_engine.audit(claim)

        unbundling = [f for f in findings if f.anomaly_type == AnomalyType.UNBUNDLING]
        assert len(unbundling) == 1


class TestImpossibleCombinations:
    """Test impossible procedure combination detection."""

    def test_detects_mutually_exclusive_procedures(self, sample_patient, sample_provider, rule_engine):
        """Should detect mutually exclusive procedures."""
        claim = Claim(
            claim_id="TEST-004",
            patient=sample_patient,
            provider=sample_provider,
            service_date=date(2024, 1, 1),
            submission_date=date(2024, 1, 5),
            lines=[
                ClaimLine(
                    line_number=1,
                    cpt_code="27447",  # Total knee replacement
                    cpt_description="Total knee replacement",
                    icd10_codes=["M17.11"],
                    units=1,
                    charged_amount=35000.00,
                    allowed_amount=18000.00,
                ),
                ClaimLine(
                    line_number=2,
                    cpt_code="27446",  # Partial knee - impossible with total
                    cpt_description="Partial knee replacement",
                    icd10_codes=["M17.11"],
                    units=1,
                    charged_amount=25000.00,
                    allowed_amount=15000.00,
                ),
            ],
            total_charged=60000.00,
        )

        findings = rule_engine.audit(claim)

        impossible = [f for f in findings if f.anomaly_type == AnomalyType.IMPOSSIBLE_COMBINATION]
        assert len(impossible) == 1
        assert impossible[0].risk_level == RiskLevel.CRITICAL


class TestFrequencyAbuse:
    """Test high units detection."""

    def test_detects_excessive_units(self, sample_patient, sample_provider, rule_engine):
        """Should detect unusually high service units."""
        claim = Claim(
            claim_id="TEST-005",
            patient=sample_patient,
            provider=sample_provider,
            service_date=date(2024, 1, 1),
            submission_date=date(2024, 1, 5),
            lines=[
                ClaimLine(
                    line_number=1,
                    cpt_code="97110",  # Threshold is 4
                    cpt_description="Therapeutic exercises",
                    icd10_codes=["M54.5"],
                    units=10,  # Excessive
                    charged_amount=800.00,
                    allowed_amount=400.00,
                ),
            ],
            total_charged=800.00,
        )

        findings = rule_engine.audit(claim)

        frequency = [f for f in findings if f.anomaly_type == AnomalyType.FREQUENCY_ABUSE]
        assert len(frequency) == 1


class TestLateSubmission:
    """Test late submission detection."""

    def test_detects_very_late_submission(self, sample_patient, sample_provider, rule_engine):
        """Should detect submissions more than 1 year after service."""
        claim = Claim(
            claim_id="TEST-006",
            patient=sample_patient,
            provider=sample_provider,
            service_date=date(2023, 1, 1),
            submission_date=date(2024, 6, 1),  # 17 months later
            lines=[
                ClaimLine(
                    line_number=1,
                    cpt_code="99214",
                    cpt_description="Office visit",
                    icd10_codes=["J06.9"],
                    units=1,
                    charged_amount=185.00,
                    allowed_amount=125.00,
                ),
            ],
            total_charged=185.00,
        )

        findings = rule_engine.audit(claim)

        late = [f for f in findings if f.anomaly_type == AnomalyType.DATE_MISMATCH]
        assert len(late) == 1
        assert late[0].risk_level == RiskLevel.HIGH


class TestRuleManagement:
    """Test rule enable/disable functionality."""

    def test_can_disable_rule(self, rule_engine):
        """Should be able to disable rules."""
        rule_engine.disable_rule("BUILTIN-001")

        rules = rule_engine.get_rules_summary()
        excessive_rule = [r for r in rules if r["rule_id"] == "BUILTIN-001"][0]
        assert excessive_rule["enabled"] is False

    def test_disabled_rule_not_executed(self, sample_patient, sample_provider, rule_engine):
        """Disabled rules should not produce findings."""
        rule_engine.disable_rule("BUILTIN-001")  # Excessive charges

        claim = Claim(
            claim_id="TEST-007",
            patient=sample_patient,
            provider=sample_provider,
            service_date=date(2024, 1, 1),
            submission_date=date(2024, 1, 5),
            lines=[
                ClaimLine(
                    line_number=1,
                    cpt_code="99214",
                    cpt_description="Office visit",
                    icd10_codes=["J06.9"],
                    units=1,
                    charged_amount=500.00,  # Would trigger excessive charges
                    allowed_amount=125.00,
                ),
            ],
            total_charged=500.00,
        )

        findings = rule_engine.audit(claim)

        excessive = [f for f in findings if f.anomaly_type == AnomalyType.EXCESSIVE_CHARGES]
        assert len(excessive) == 0
