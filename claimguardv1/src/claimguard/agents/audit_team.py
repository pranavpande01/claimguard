"""
Audit Team - Orchestrates multi-agent claim auditing.

This module coordinates the ClaimAnalyzer, FraudDetector, and
RecommendationAgent to perform comprehensive claim audits.
"""

from dataclasses import dataclass
from typing import Optional
from datetime import datetime

from ..core.models import Claim, AuditFinding, AuditResult, RiskLevel
from ..core.rules import RuleEngine
from .claim_analyzer import ClaimAnalyzerAgent
from .fraud_detector import FraudDetectorAgent, HistoricalContextBuilder
from .recommendation_agent import RecommendationAgent


@dataclass
class AuditConfig:
    """Configuration for the audit team."""
    enable_rule_engine: bool = True
    enable_ai_analysis: bool = True
    enable_fraud_detection: bool = True
    analyzer_model: str = "gemini-2.5-flash"
    fraud_model: str = "gemini-2.5-flash"
    recommendation_model: str = "gemini-2.5-pro"
    debug: bool = False


class AuditTeam:
    """
    Multi-agent team for comprehensive claim auditing.

    Coordinates:
    1. Rule Engine - Fast, deterministic checks
    2. Claim Analyzer - AI-powered structure validation
    3. Fraud Detector - AI-powered fraud pattern detection
    4. Recommendation Agent - Synthesizes findings into actions

    The team can run in different modes:
    - Full: All components enabled
    - Rules Only: Just deterministic rule checks
    - AI Only: Just AI-powered analysis
    """

    def __init__(self, config: Optional[AuditConfig] = None):
        self.config = config or AuditConfig()

        # Initialize components based on config
        self.rule_engine = RuleEngine() if self.config.enable_rule_engine else None

        if self.config.enable_ai_analysis:
            self.analyzer = ClaimAnalyzerAgent(
                model_id=self.config.analyzer_model,
                debug=self.config.debug,
            )
        else:
            self.analyzer = None

        if self.config.enable_fraud_detection:
            self.fraud_detector = FraudDetectorAgent(
                model_id=self.config.fraud_model,
                debug=self.config.debug,
            )
        else:
            self.fraud_detector = None

        self.recommender = RecommendationAgent(
            model_id=self.config.recommendation_model,
            debug=self.config.debug,
        )

    def audit(
        self,
        claim: Claim,
        historical_context: Optional[str] = None,
    ) -> AuditResult:
        """
        Perform comprehensive audit of a claim.

        Args:
            claim: The claim to audit
            historical_context: Optional historical data for context

        Returns:
            Complete AuditResult with all findings and recommendations
        """
        all_findings: list[AuditFinding] = []

        # Stage 1: Rule-based checks (fast, deterministic)
        if self.rule_engine:
            if self.config.debug:
                print(f"[AuditTeam] Running rule engine...")
            rule_findings = self.rule_engine.audit(claim)
            all_findings.extend(rule_findings)
            if self.config.debug:
                print(f"[AuditTeam] Rule engine found {len(rule_findings)} issues")

        # Stage 2: AI-powered claim analysis
        if self.analyzer:
            if self.config.debug:
                print(f"[AuditTeam] Running AI claim analyzer...")
            analysis_result = self.analyzer.analyze(claim)
            analyzer_findings = self.analyzer.to_findings(analysis_result, claim.claim_id)
            all_findings.extend(analyzer_findings)
            if self.config.debug:
                print(f"[AuditTeam] Analyzer found {len(analyzer_findings)} issues")

        # Stage 3: AI-powered fraud detection
        if self.fraud_detector:
            if self.config.debug:
                print(f"[AuditTeam] Running AI fraud detector...")
            fraud_analysis = self.fraud_detector.detect(claim, historical_context)
            fraud_findings = self.fraud_detector.to_findings(fraud_analysis, claim.claim_id)
            all_findings.extend(fraud_findings)
            if self.config.debug:
                print(f"[AuditTeam] Fraud detector found {len(fraud_findings)} issues")

        # Deduplicate findings with same anomaly type and similar description
        all_findings = self._deduplicate_findings(all_findings)

        # Stage 4: Generate recommendations
        if self.config.debug:
            print(f"[AuditTeam] Generating recommendations for {len(all_findings)} findings...")

        recommendation = self.recommender.recommend(claim, all_findings)

        # Build final result
        return self.recommender.to_audit_result(claim, all_findings, recommendation)

    def audit_batch(
        self,
        claims: list[Claim],
        get_historical_context: Optional[callable] = None,
    ) -> list[AuditResult]:
        """
        Audit multiple claims.

        Args:
            claims: List of claims to audit
            get_historical_context: Optional function to get context for each claim

        Returns:
            List of audit results
        """
        results = []
        for i, claim in enumerate(claims):
            if self.config.debug:
                print(f"[AuditTeam] Auditing claim {i + 1}/{len(claims)}: {claim.claim_id}")

            context = None
            if get_historical_context:
                context = get_historical_context(claim)

            result = self.audit(claim, context)
            results.append(result)

        return results

    def _deduplicate_findings(
        self,
        findings: list[AuditFinding],
    ) -> list[AuditFinding]:
        """Remove duplicate findings based on anomaly type and description."""
        seen = set()
        unique = []

        for finding in findings:
            # Create a key based on type and first 50 chars of description
            key = (finding.anomaly_type, finding.description[:50].lower())
            if key not in seen:
                seen.add(key)
                unique.append(finding)

        return unique

    def quick_audit(self, claim: Claim) -> AuditResult:
        """
        Perform quick audit using only rule engine.

        Faster than full audit but less comprehensive.
        """
        if not self.rule_engine:
            self.rule_engine = RuleEngine()

        findings = self.rule_engine.audit(claim)

        # Determine overall risk
        if not findings:
            overall_risk = RiskLevel.LOW
        else:
            overall_risk = max(
                (f.risk_level for f in findings),
                key=lambda r: list(RiskLevel).index(r),
            )

        total_savings = sum(f.potential_savings for f in findings)

        return AuditResult(
            claim_id=claim.claim_id,
            audit_timestamp=datetime.now(),
            findings=findings,
            overall_risk=overall_risk,
            total_potential_savings=total_savings,
            recommendation="Quick audit - rule-based checks only",
            audited_by="claimguard-v0.1-quick",
        )

    def get_audit_stats(self, results: list[AuditResult]) -> dict:
        """Generate statistics from audit results."""
        total_claims = len(results)
        total_findings = sum(r.finding_count for r in results)
        total_savings = sum(r.total_potential_savings for r in results)

        risk_distribution = {level: 0 for level in RiskLevel}
        for result in results:
            risk_distribution[result.overall_risk] += 1

        anomaly_counts: dict[str, int] = {}
        for result in results:
            for finding in result.findings:
                key = finding.anomaly_type.value
                anomaly_counts[key] = anomaly_counts.get(key, 0) + 1

        return {
            "total_claims_audited": total_claims,
            "total_findings": total_findings,
            "total_potential_savings": total_savings,
            "average_findings_per_claim": total_findings / total_claims if total_claims else 0,
            "average_savings_per_claim": total_savings / total_claims if total_claims else 0,
            "risk_distribution": {k.value: v for k, v in risk_distribution.items()},
            "anomaly_type_counts": anomaly_counts,
            "critical_claims": sum(1 for r in results if r.has_critical_findings),
        }
