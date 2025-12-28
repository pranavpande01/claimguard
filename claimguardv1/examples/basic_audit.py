#!/usr/bin/env python3
"""
Basic example of using ClaimGuard to audit a claim.

This example demonstrates:
1. Creating a claim from scratch
2. Running a quick (rule-based) audit
3. Running a full (AI-powered) audit
4. Interpreting the results
"""

import os
import sys
from datetime import date
from pathlib import Path

# Add src to path for development
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.claimguard.core.models import (
    Claim, ClaimLine, Provider, Patient, RiskLevel
)
from src.claimguard.agents.audit_team import AuditTeam, AuditConfig


def create_sample_claim() -> Claim:
    """Create a sample claim with some suspicious patterns."""
    return Claim(
        claim_id="DEMO-2024-001",
        patient=Patient(
            member_id="MBR-DEMO-001",
            first_name="Test",
            last_name="Patient",
            date_of_birth=date(1980, 6, 15),
            gender="M",
            plan_type="PPO",
        ),
        provider=Provider(
            npi="1234567890",
            name="Dr. Demo Provider",
            specialty="Internal Medicine",
            state="CA",
        ),
        service_date=date(2024, 11, 1),
        submission_date=date(2024, 11, 15),
        lines=[
            ClaimLine(
                line_number=1,
                cpt_code="99214",
                cpt_description="Office visit, moderate complexity",
                icd10_codes=["J06.9"],
                units=1,
                charged_amount=500.00,  # Excessive for this code
                allowed_amount=125.00,
                modifier=None,
            ),
            ClaimLine(
                line_number=2,
                cpt_code="36415",
                cpt_description="Venipuncture",
                icd10_codes=["J06.9"],
                units=1,
                charged_amount=35.00,
                allowed_amount=15.00,
                modifier=None,
            ),
        ],
        total_charged=535.00,
    )


def main():
    print("=" * 60)
    print("ClaimGuard - Basic Audit Example")
    print("=" * 60)

    # Create sample claim
    claim = create_sample_claim()

    print(f"\nClaim ID: {claim.claim_id}")
    print(f"Patient: {claim.patient.first_name} {claim.patient.last_name}")
    print(f"Provider: {claim.provider.name}")
    print(f"Total Charged: ${claim.total_charged:,.2f}")
    print(f"Line Items: {claim.line_count}")

    # Method 1: Quick audit (rule-based only)
    print("\n" + "-" * 40)
    print("Running Quick Audit (Rules Only)...")
    print("-" * 40)

    team = AuditTeam()
    quick_result = team.quick_audit(claim)

    print(f"\nOverall Risk: {quick_result.overall_risk.value.upper()}")
    print(f"Findings: {quick_result.finding_count}")
    print(f"Potential Savings: ${quick_result.total_potential_savings:,.2f}")

    if quick_result.findings:
        print("\nFindings:")
        for i, finding in enumerate(quick_result.findings, 1):
            print(f"  {i}. [{finding.risk_level.value.upper()}] {finding.anomaly_type.value}")
            print(f"     {finding.description}")
            print(f"     Recommendation: {finding.recommendation}")

    # Method 2: Full audit (with AI) - only if API key is set
    if os.getenv("GOOGLE_API_KEY"):
        print("\n" + "-" * 40)
        print("Running Full Audit (with AI)...")
        print("-" * 40)

        config = AuditConfig(
            enable_rule_engine=True,
            enable_ai_analysis=True,
            enable_fraud_detection=True,
            debug=True,
        )

        full_team = AuditTeam(config)
        full_result = full_team.audit(claim)

        print(f"\nOverall Risk: {full_result.overall_risk.value.upper()}")
        print(f"Findings: {full_result.finding_count}")
        print(f"Potential Savings: ${full_result.total_potential_savings:,.2f}")

        if full_result.findings:
            print("\nAll Findings:")
            for i, finding in enumerate(full_result.findings, 1):
                print(f"  {i}. [{finding.risk_level.value.upper()}] {finding.anomaly_type.value}")
                print(f"     {finding.description}")
                print(f"     Confidence: {finding.confidence_score:.0%}")

        print(f"\nRecommendation: {full_result.recommendation}")
    else:
        print("\n⚠️  GOOGLE_API_KEY not set - skipping AI-powered audit")
        print("   Set the environment variable to enable full audit capabilities")

    print("\n" + "=" * 60)
    print("Audit Complete")
    print("=" * 60)


if __name__ == "__main__":
    main()
