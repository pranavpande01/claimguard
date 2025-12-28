"""
Core data models for medical claims and audit findings.

This module defines the fundamental data structures used throughout
the ClaimGuard system for representing claims, providers, patients,
and audit results.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Optional
import json


class RiskLevel(Enum):
    """Risk classification for audit findings."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AnomalyType(Enum):
    """Types of anomalies that can be detected in claims."""
    DUPLICATE_CLAIM = "duplicate_claim"
    UPCODING = "upcoding"
    UNBUNDLING = "unbundling"
    IMPOSSIBLE_COMBINATION = "impossible_combination"
    FREQUENCY_ABUSE = "frequency_abuse"
    PHANTOM_BILLING = "phantom_billing"
    DATE_MISMATCH = "date_mismatch"
    PROVIDER_MISMATCH = "provider_mismatch"
    EXCESSIVE_CHARGES = "excessive_charges"
    MISSING_DOCUMENTATION = "missing_documentation"
    MODIFIER_ABUSE = "modifier_abuse"
    PLACE_OF_SERVICE_ERROR = "place_of_service_error"


@dataclass
class Provider:
    """Healthcare provider information."""
    npi: str  # National Provider Identifier
    name: str
    specialty: str
    tax_id: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    credential_status: str = "active"

    def to_dict(self) -> dict:
        return {
            "npi": self.npi,
            "name": self.name,
            "specialty": self.specialty,
            "tax_id": self.tax_id,
            "address": self.address,
            "state": self.state,
            "credential_status": self.credential_status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Provider":
        return cls(**data)


@dataclass
class Patient:
    """Patient information."""
    member_id: str
    first_name: str
    last_name: str
    date_of_birth: date
    gender: str
    plan_type: str = "PPO"

    @property
    def age(self) -> int:
        today = date.today()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

    def to_dict(self) -> dict:
        return {
            "member_id": self.member_id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "date_of_birth": self.date_of_birth.isoformat(),
            "gender": self.gender,
            "plan_type": self.plan_type,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Patient":
        data = data.copy()
        if isinstance(data["date_of_birth"], str):
            data["date_of_birth"] = date.fromisoformat(data["date_of_birth"])
        return cls(**data)


@dataclass
class ClaimLine:
    """Individual line item within a claim."""
    line_number: int
    cpt_code: str  # Current Procedural Terminology
    cpt_description: str
    icd10_codes: list[str]  # Diagnosis codes
    units: int
    charged_amount: float
    allowed_amount: Optional[float] = None
    modifier: Optional[str] = None
    place_of_service: str = "11"  # Office

    def to_dict(self) -> dict:
        return {
            "line_number": self.line_number,
            "cpt_code": self.cpt_code,
            "cpt_description": self.cpt_description,
            "icd10_codes": self.icd10_codes,
            "units": self.units,
            "charged_amount": self.charged_amount,
            "allowed_amount": self.allowed_amount,
            "modifier": self.modifier,
            "place_of_service": self.place_of_service,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ClaimLine":
        return cls(**data)


@dataclass
class Claim:
    """Complete medical insurance claim."""
    claim_id: str
    patient: Patient
    provider: Provider
    service_date: date
    submission_date: date
    lines: list[ClaimLine]
    total_charged: float
    claim_type: str = "professional"  # professional, institutional, dental
    status: str = "pending"

    @property
    def total_allowed(self) -> float:
        return sum(
            line.allowed_amount or 0
            for line in self.lines
        )

    @property
    def line_count(self) -> int:
        return len(self.lines)

    @property
    def unique_cpt_codes(self) -> set[str]:
        return {line.cpt_code for line in self.lines}

    @property
    def all_icd10_codes(self) -> set[str]:
        codes = set()
        for line in self.lines:
            codes.update(line.icd10_codes)
        return codes

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "patient": self.patient.to_dict(),
            "provider": self.provider.to_dict(),
            "service_date": self.service_date.isoformat(),
            "submission_date": self.submission_date.isoformat(),
            "lines": [line.to_dict() for line in self.lines],
            "total_charged": self.total_charged,
            "claim_type": self.claim_type,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Claim":
        data = data.copy()
        data["patient"] = Patient.from_dict(data["patient"])
        data["provider"] = Provider.from_dict(data["provider"])
        if isinstance(data["service_date"], str):
            data["service_date"] = date.fromisoformat(data["service_date"])
        if isinstance(data["submission_date"], str):
            data["submission_date"] = date.fromisoformat(data["submission_date"])
        data["lines"] = [ClaimLine.from_dict(line) for line in data["lines"]]
        return cls(**data)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "Claim":
        return cls.from_dict(json.loads(json_str))


@dataclass
class AuditFinding:
    """Individual finding from claim audit."""
    finding_id: str
    anomaly_type: AnomalyType
    risk_level: RiskLevel
    description: str
    affected_lines: list[int]
    evidence: str
    recommendation: str
    potential_savings: float = 0.0
    confidence_score: float = 0.0

    def to_dict(self) -> dict:
        return {
            "finding_id": self.finding_id,
            "anomaly_type": self.anomaly_type.value,
            "risk_level": self.risk_level.value,
            "description": self.description,
            "affected_lines": self.affected_lines,
            "evidence": self.evidence,
            "recommendation": self.recommendation,
            "potential_savings": self.potential_savings,
            "confidence_score": self.confidence_score,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AuditFinding":
        data = data.copy()
        data["anomaly_type"] = AnomalyType(data["anomaly_type"])
        data["risk_level"] = RiskLevel(data["risk_level"])
        return cls(**data)


@dataclass
class AuditResult:
    """Complete audit result for a claim."""
    claim_id: str
    audit_timestamp: datetime
    findings: list[AuditFinding]
    overall_risk: RiskLevel
    total_potential_savings: float
    recommendation: str
    audited_by: str = "claimguard-v0.1"

    @property
    def finding_count(self) -> int:
        return len(self.findings)

    @property
    def has_critical_findings(self) -> bool:
        return any(f.risk_level == RiskLevel.CRITICAL for f in self.findings)

    @property
    def findings_by_risk(self) -> dict[RiskLevel, list[AuditFinding]]:
        result: dict[RiskLevel, list[AuditFinding]] = {
            level: [] for level in RiskLevel
        }
        for finding in self.findings:
            result[finding.risk_level].append(finding)
        return result

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "audit_timestamp": self.audit_timestamp.isoformat(),
            "findings": [f.to_dict() for f in self.findings],
            "overall_risk": self.overall_risk.value,
            "total_potential_savings": self.total_potential_savings,
            "recommendation": self.recommendation,
            "audited_by": self.audited_by,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AuditResult":
        data = data.copy()
        data["audit_timestamp"] = datetime.fromisoformat(data["audit_timestamp"])
        data["findings"] = [AuditFinding.from_dict(f) for f in data["findings"]]
        data["overall_risk"] = RiskLevel(data["overall_risk"])
        return cls(**data)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def summary(self) -> str:
        """Generate a human-readable summary of the audit."""
        lines = [
            f"Audit Summary for Claim {self.claim_id}",
            "=" * 50,
            f"Overall Risk: {self.overall_risk.value.upper()}",
            f"Findings: {self.finding_count}",
            f"Potential Savings: ${self.total_potential_savings:,.2f}",
            "",
            "Findings Breakdown:",
        ]

        for level in RiskLevel:
            count = len(self.findings_by_risk[level])
            if count > 0:
                lines.append(f"  - {level.value.upper()}: {count}")

        lines.extend(["", f"Recommendation: {self.recommendation}"])
        return "\n".join(lines)
