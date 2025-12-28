"""
Rule engine for claim auditing.

Defines business rules that detect common billing anomalies
and fraud patterns in medical claims.
"""

from dataclasses import dataclass, field
from typing import Callable, Optional
from datetime import date, timedelta
import re

from .models import Claim, AuditFinding, AnomalyType, RiskLevel


@dataclass
class AuditRule:
    """Definition of an audit rule."""
    rule_id: str
    name: str
    description: str
    anomaly_type: AnomalyType
    check_fn: Callable[[Claim], Optional[AuditFinding]]
    enabled: bool = True
    priority: int = 1


class RuleEngine:
    """
    Engine that applies audit rules to claims.

    Supports both built-in rules and custom rule definitions.
    Rules are evaluated in priority order.
    """

    def __init__(self):
        self.rules: list[AuditRule] = []
        self._register_builtin_rules()

    def _register_builtin_rules(self):
        """Register all built-in audit rules."""

        # Rule: Excessive charges compared to allowed amounts
        def check_excessive_charges(claim: Claim) -> Optional[AuditFinding]:
            suspicious_lines = []
            total_excess = 0.0

            for line in claim.lines:
                if line.allowed_amount and line.allowed_amount > 0:
                    ratio = line.charged_amount / line.allowed_amount
                    if ratio > 3.0:  # More than 3x allowed amount
                        suspicious_lines.append(line.line_number)
                        total_excess += line.charged_amount - line.allowed_amount

            if suspicious_lines:
                return AuditFinding(
                    finding_id=f"{claim.claim_id}-EXC-001",
                    anomaly_type=AnomalyType.EXCESSIVE_CHARGES,
                    risk_level=RiskLevel.HIGH if total_excess > 1000 else RiskLevel.MEDIUM,
                    description=f"Charges exceed 3x allowed amount on {len(suspicious_lines)} line(s)",
                    affected_lines=suspicious_lines,
                    evidence=f"Total excess charges: ${total_excess:,.2f}",
                    recommendation="Review charges against fee schedule",
                    potential_savings=total_excess * 0.8,
                    confidence_score=0.85,
                )
            return None

        self.rules.append(AuditRule(
            rule_id="BUILTIN-001",
            name="Excessive Charges",
            description="Detect charges significantly above allowed amounts",
            anomaly_type=AnomalyType.EXCESSIVE_CHARGES,
            check_fn=check_excessive_charges,
            priority=1,
        ))

        # Rule: Unbundling detection (billing separately for bundled procedures)
        BUNDLED_CODES = {
            ("99213", "36415"): "Office visit with venipuncture should be bundled",
            ("99214", "36415"): "Office visit with venipuncture should be bundled",
            ("43239", "43235"): "Upper GI endoscopy with biopsy includes diagnostic",
            ("27447", "27446"): "Total knee replacement includes partial",
        }

        def check_unbundling(claim: Claim) -> Optional[AuditFinding]:
            codes = claim.unique_cpt_codes
            affected_lines = []
            evidence_parts = []

            for (code1, code2), reason in BUNDLED_CODES.items():
                if code1 in codes and code2 in codes:
                    for line in claim.lines:
                        if line.cpt_code in (code1, code2):
                            affected_lines.append(line.line_number)
                    evidence_parts.append(f"{code1}+{code2}: {reason}")

            if affected_lines:
                return AuditFinding(
                    finding_id=f"{claim.claim_id}-UNB-001",
                    anomaly_type=AnomalyType.UNBUNDLING,
                    risk_level=RiskLevel.HIGH,
                    description="Potentially unbundled procedures detected",
                    affected_lines=list(set(affected_lines)),
                    evidence="; ".join(evidence_parts),
                    recommendation="Review for proper bundling of related procedures",
                    potential_savings=sum(
                        claim.lines[i - 1].charged_amount * 0.5
                        for i in affected_lines if i <= len(claim.lines)
                    ) / len(affected_lines) if affected_lines else 0,
                    confidence_score=0.90,
                )
            return None

        self.rules.append(AuditRule(
            rule_id="BUILTIN-002",
            name="Unbundling Detection",
            description="Detect separately billed procedures that should be bundled",
            anomaly_type=AnomalyType.UNBUNDLING,
            check_fn=check_unbundling,
            priority=2,
        ))

        # Rule: Impossible procedure combinations
        IMPOSSIBLE_COMBOS = {
            ("27447", "27446"): "Cannot bill both total and partial knee replacement",
            ("59400", "59510"): "Cannot bill both vaginal and cesarean delivery",
            ("43644", "43645"): "Cannot bill both lap band and gastric bypass same day",
        }

        def check_impossible_combinations(claim: Claim) -> Optional[AuditFinding]:
            codes = claim.unique_cpt_codes

            for (code1, code2), reason in IMPOSSIBLE_COMBOS.items():
                if code1 in codes and code2 in codes:
                    affected = [
                        line.line_number for line in claim.lines
                        if line.cpt_code in (code1, code2)
                    ]
                    return AuditFinding(
                        finding_id=f"{claim.claim_id}-IMP-001",
                        anomaly_type=AnomalyType.IMPOSSIBLE_COMBINATION,
                        risk_level=RiskLevel.CRITICAL,
                        description="Mutually exclusive procedures billed together",
                        affected_lines=affected,
                        evidence=f"{code1} and {code2}: {reason}",
                        recommendation="Deny claim pending medical review",
                        potential_savings=claim.total_charged,
                        confidence_score=0.98,
                    )
            return None

        self.rules.append(AuditRule(
            rule_id="BUILTIN-003",
            name="Impossible Combinations",
            description="Detect mutually exclusive procedure combinations",
            anomaly_type=AnomalyType.IMPOSSIBLE_COMBINATION,
            check_fn=check_impossible_combinations,
            priority=1,
        ))

        # Rule: High units count (frequency abuse)
        HIGH_UNIT_THRESHOLDS = {
            "99213": 1,  # Office visit - should only be 1 per day
            "99214": 1,
            "99215": 1,
            "90834": 2,  # Psychotherapy - max 2 sessions per day
            "97110": 4,  # Therapeutic exercises - max 4 units typical
        }

        def check_frequency_abuse(claim: Claim) -> Optional[AuditFinding]:
            affected_lines = []
            evidence_parts = []

            for line in claim.lines:
                threshold = HIGH_UNIT_THRESHOLDS.get(line.cpt_code, 10)
                if line.units > threshold:
                    affected_lines.append(line.line_number)
                    evidence_parts.append(
                        f"Line {line.line_number}: {line.cpt_code} billed {line.units} units "
                        f"(threshold: {threshold})"
                    )

            if affected_lines:
                return AuditFinding(
                    finding_id=f"{claim.claim_id}-FRQ-001",
                    anomaly_type=AnomalyType.FREQUENCY_ABUSE,
                    risk_level=RiskLevel.MEDIUM,
                    description="Unusually high service units detected",
                    affected_lines=affected_lines,
                    evidence="; ".join(evidence_parts),
                    recommendation="Request documentation for medical necessity",
                    potential_savings=sum(
                        claim.lines[i - 1].charged_amount * 0.3
                        for i in affected_lines if i <= len(claim.lines)
                    ),
                    confidence_score=0.75,
                )
            return None

        self.rules.append(AuditRule(
            rule_id="BUILTIN-004",
            name="Frequency Abuse",
            description="Detect unusually high service unit counts",
            anomaly_type=AnomalyType.FREQUENCY_ABUSE,
            check_fn=check_frequency_abuse,
            priority=2,
        ))

        # Rule: Age-inappropriate procedures
        def check_age_appropriateness(claim: Claim) -> Optional[AuditFinding]:
            patient_age = claim.patient.age
            affected_lines = []
            evidence_parts = []

            PEDIATRIC_ONLY = {"99381", "99382", "99391", "99392"}  # Preventive visits
            ADULT_ONLY = {"G0101", "G0102"}  # Screening procedures
            SENIOR_ONLY = {"G0442", "G0443"}  # Medicare screening

            for line in claim.lines:
                if line.cpt_code in PEDIATRIC_ONLY and patient_age > 17:
                    affected_lines.append(line.line_number)
                    evidence_parts.append(
                        f"Pediatric code {line.cpt_code} used for {patient_age}-year-old"
                    )
                elif line.cpt_code in ADULT_ONLY and patient_age < 18:
                    affected_lines.append(line.line_number)
                    evidence_parts.append(
                        f"Adult code {line.cpt_code} used for {patient_age}-year-old"
                    )
                elif line.cpt_code in SENIOR_ONLY and patient_age < 65:
                    affected_lines.append(line.line_number)
                    evidence_parts.append(
                        f"Medicare screening code {line.cpt_code} used for {patient_age}-year-old"
                    )

            if affected_lines:
                return AuditFinding(
                    finding_id=f"{claim.claim_id}-AGE-001",
                    anomaly_type=AnomalyType.IMPOSSIBLE_COMBINATION,
                    risk_level=RiskLevel.HIGH,
                    description="Age-inappropriate procedure codes detected",
                    affected_lines=affected_lines,
                    evidence="; ".join(evidence_parts),
                    recommendation="Verify correct CPT code for patient age group",
                    potential_savings=sum(
                        claim.lines[i - 1].charged_amount
                        for i in affected_lines if i <= len(claim.lines)
                    ),
                    confidence_score=0.95,
                )
            return None

        self.rules.append(AuditRule(
            rule_id="BUILTIN-005",
            name="Age Appropriateness",
            description="Detect procedures inappropriate for patient age",
            anomaly_type=AnomalyType.IMPOSSIBLE_COMBINATION,
            check_fn=check_age_appropriateness,
            priority=1,
        ))

        # Rule: Modifier abuse patterns
        def check_modifier_abuse(claim: Claim) -> Optional[AuditFinding]:
            modifier_25_count = sum(
                1 for line in claim.lines if line.modifier == "25"
            )
            modifier_59_count = sum(
                1 for line in claim.lines if line.modifier == "59"
            )

            if modifier_25_count > 2 or modifier_59_count > 3:
                affected = [
                    line.line_number for line in claim.lines
                    if line.modifier in ("25", "59")
                ]
                return AuditFinding(
                    finding_id=f"{claim.claim_id}-MOD-001",
                    anomaly_type=AnomalyType.MODIFIER_ABUSE,
                    risk_level=RiskLevel.MEDIUM,
                    description="Excessive use of payment-increasing modifiers",
                    affected_lines=affected,
                    evidence=f"Modifier 25: {modifier_25_count}x, Modifier 59: {modifier_59_count}x",
                    recommendation="Review medical records for modifier justification",
                    potential_savings=claim.total_charged * 0.15,
                    confidence_score=0.70,
                )
            return None

        self.rules.append(AuditRule(
            rule_id="BUILTIN-006",
            name="Modifier Abuse",
            description="Detect excessive use of payment-increasing modifiers",
            anomaly_type=AnomalyType.MODIFIER_ABUSE,
            check_fn=check_modifier_abuse,
            priority=3,
        ))

        # Rule: Late submission (potential backdating)
        def check_late_submission(claim: Claim) -> Optional[AuditFinding]:
            days_between = (claim.submission_date - claim.service_date).days

            if days_between > 365:
                return AuditFinding(
                    finding_id=f"{claim.claim_id}-DTE-001",
                    anomaly_type=AnomalyType.DATE_MISMATCH,
                    risk_level=RiskLevel.HIGH,
                    description="Claim submitted more than 1 year after service date",
                    affected_lines=[],
                    evidence=f"Service date: {claim.service_date}, Submission: {claim.submission_date} ({days_between} days)",
                    recommendation="Verify timely filing and service date accuracy",
                    potential_savings=claim.total_charged,
                    confidence_score=0.80,
                )
            elif days_between > 180:
                return AuditFinding(
                    finding_id=f"{claim.claim_id}-DTE-002",
                    anomaly_type=AnomalyType.DATE_MISMATCH,
                    risk_level=RiskLevel.LOW,
                    description="Claim submitted 6+ months after service date",
                    affected_lines=[],
                    evidence=f"Service date: {claim.service_date}, Submission: {claim.submission_date} ({days_between} days)",
                    recommendation="Flag for timely filing review",
                    potential_savings=0,
                    confidence_score=0.60,
                )
            return None

        self.rules.append(AuditRule(
            rule_id="BUILTIN-007",
            name="Late Submission",
            description="Detect claims with suspicious service-to-submission gaps",
            anomaly_type=AnomalyType.DATE_MISMATCH,
            check_fn=check_late_submission,
            priority=3,
        ))

    def add_rule(self, rule: AuditRule):
        """Add a custom rule to the engine."""
        self.rules.append(rule)
        self.rules.sort(key=lambda r: r.priority)

    def disable_rule(self, rule_id: str):
        """Disable a rule by ID."""
        for rule in self.rules:
            if rule.rule_id == rule_id:
                rule.enabled = False
                break

    def enable_rule(self, rule_id: str):
        """Enable a rule by ID."""
        for rule in self.rules:
            if rule.rule_id == rule_id:
                rule.enabled = True
                break

    def audit(self, claim: Claim) -> list[AuditFinding]:
        """
        Run all enabled rules against a claim.

        Args:
            claim: The claim to audit

        Returns:
            List of audit findings from all triggered rules
        """
        findings = []

        for rule in self.rules:
            if not rule.enabled:
                continue

            try:
                finding = rule.check_fn(claim)
                if finding:
                    findings.append(finding)
            except Exception as e:
                # Log but don't fail the entire audit
                print(f"Warning: Rule {rule.rule_id} failed: {e}")

        return findings

    def get_rules_summary(self) -> list[dict]:
        """Get summary of all registered rules."""
        return [
            {
                "rule_id": r.rule_id,
                "name": r.name,
                "description": r.description,
                "anomaly_type": r.anomaly_type.value,
                "enabled": r.enabled,
                "priority": r.priority,
            }
            for r in self.rules
        ]
