"""
Fraud Detector Agent - Identifies potential fraud patterns.

This agent uses LLM reasoning to detect complex fraud patterns
that rule-based systems might miss.
"""

from dataclasses import dataclass
from typing import Optional
import json

from agno.agent import Agent
from agno.models.google import Gemini

from ..core.models import Claim, AuditFinding, RiskLevel, AnomalyType


FRAUD_DETECTOR_PROMPT = """You are an expert healthcare fraud investigator with deep knowledge of:

1. COMMON FRAUD SCHEMES:
   - Upcoding: Billing for more expensive services than provided
   - Unbundling: Separately billing for services that should be bundled
   - Phantom billing: Charging for services never rendered
   - Duplicate billing: Submitting the same claim multiple times
   - Kickback schemes: Referral patterns suggesting illegal payments

2. RED FLAGS TO LOOK FOR:
   - Unusual procedure combinations
   - Services inconsistent with diagnosis
   - High-cost procedures on new patients
   - Patterns suggesting doctor shopping
   - Weekend/holiday services for non-emergencies
   - Excessive modifiers to increase payment

3. INDUSTRY KNOWLEDGE:
   - Typical charge ranges by procedure
   - Expected units per service type
   - Common modifier usage patterns
   - Place of service appropriateness

When analyzing claims, provide:
- Specific fraud patterns detected
- Risk assessment (low/medium/high/critical)
- Evidence supporting your findings
- Confidence level in your assessment

Output in structured JSON format."""


@dataclass
class FraudAnalysis:
    """Result from fraud detection analysis."""
    fraud_likelihood: float  # 0-1
    detected_patterns: list[dict]
    risk_factors: list[str]
    recommended_actions: list[str]
    raw_response: str


class FraudDetectorAgent:
    """
    Agent specialized in detecting healthcare fraud patterns.

    Uses LLM to perform nuanced analysis that goes beyond
    simple rule matching to detect complex fraud schemes.
    """

    def __init__(
        self,
        model_id: str = "gemini-2.5-flash",
        debug: bool = False,
    ):
        self.model_id = model_id
        self.debug = debug
        self._agent: Optional[Agent] = None

    def _get_agent(self) -> Agent:
        """Lazy initialization of the agent."""
        if self._agent is None:
            self._agent = Agent(
                name="FraudDetector",
                model=Gemini(id=self.model_id),
                instructions=FRAUD_DETECTOR_PROMPT,
                markdown=False,
            )
        return self._agent

    def detect(
        self,
        claim: Claim,
        historical_context: Optional[str] = None,
    ) -> FraudAnalysis:
        """
        Analyze a claim for potential fraud patterns.

        Args:
            claim: The claim to analyze
            historical_context: Optional context about patient/provider history

        Returns:
            FraudAnalysis with detected patterns and risk assessment
        """
        context_section = ""
        if historical_context:
            context_section = f"""
HISTORICAL CONTEXT:
{historical_context}
"""

        prompt = f"""Analyze this medical claim for potential fraud patterns:

CLAIM DATA:
```json
{claim.to_json()}
```
{context_section}
Provide your fraud analysis in this exact JSON format:
{{
    "fraud_likelihood": 0.0-1.0,
    "detected_patterns": [
        {{
            "pattern_name": "name of the pattern",
            "pattern_type": "upcoding|unbundling|phantom|duplicate|kickback|other",
            "description": "detailed description",
            "affected_lines": [1, 2],
            "evidence": "specific evidence",
            "risk_level": "low|medium|high|critical",
            "confidence": 0.0-1.0,
            "potential_overpayment": 0.00
        }}
    ],
    "risk_factors": ["factor1", "factor2"],
    "recommended_actions": ["action1", "action2"]
}}

Be specific and evidence-based. Avoid false positives - only flag genuine concerns."""

        agent = self._get_agent()
        response = agent.run(prompt)
        response_text = response.content if hasattr(response, 'content') else str(response)

        if self.debug:
            print(f"[FraudDetector] Raw response: {response_text}")

        try:
            json_str = self._extract_json(response_text)
            data = json.loads(json_str)

            return FraudAnalysis(
                fraud_likelihood=float(data.get("fraud_likelihood", 0.0)),
                detected_patterns=data.get("detected_patterns", []),
                risk_factors=data.get("risk_factors", []),
                recommended_actions=data.get("recommended_actions", []),
                raw_response=response_text,
            )
        except json.JSONDecodeError:
            return FraudAnalysis(
                fraud_likelihood=0.0,
                detected_patterns=[],
                risk_factors=["Analysis parsing failed"],
                recommended_actions=["Manual review recommended"],
                raw_response=response_text,
            )

    def _extract_json(self, text: str) -> str:
        """Extract JSON from text that might contain markdown code blocks."""
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            if end > start:
                return text[start:end].strip()

        if "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            if end > start:
                return text[start:end].strip()

        if "{" in text:
            start = text.find("{")
            depth = 0
            for i, char in enumerate(text[start:], start):
                if char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        return text[start:i + 1]

        return text

    def to_findings(self, analysis: FraudAnalysis, claim_id: str) -> list[AuditFinding]:
        """Convert fraud analysis to audit findings."""
        findings = []

        PATTERN_TYPE_MAP = {
            "upcoding": AnomalyType.UPCODING,
            "unbundling": AnomalyType.UNBUNDLING,
            "phantom": AnomalyType.PHANTOM_BILLING,
            "duplicate": AnomalyType.DUPLICATE_CLAIM,
            "kickback": AnomalyType.PROVIDER_MISMATCH,
            "other": AnomalyType.MISSING_DOCUMENTATION,
        }

        RISK_LEVEL_MAP = {
            "low": RiskLevel.LOW,
            "medium": RiskLevel.MEDIUM,
            "high": RiskLevel.HIGH,
            "critical": RiskLevel.CRITICAL,
        }

        for i, pattern in enumerate(analysis.detected_patterns):
            anomaly_type = PATTERN_TYPE_MAP.get(
                pattern.get("pattern_type", "other"),
                AnomalyType.MISSING_DOCUMENTATION,
            )
            risk_level = RISK_LEVEL_MAP.get(
                pattern.get("risk_level", "medium"),
                RiskLevel.MEDIUM,
            )

            findings.append(AuditFinding(
                finding_id=f"{claim_id}-FRD-{i + 1:03d}",
                anomaly_type=anomaly_type,
                risk_level=risk_level,
                description=pattern.get("description", pattern.get("pattern_name", "Unknown pattern")),
                affected_lines=pattern.get("affected_lines", []),
                evidence=pattern.get("evidence", "Detected by AI analysis"),
                recommendation=analysis.recommended_actions[i] if i < len(analysis.recommended_actions) else "Review claim",
                potential_savings=float(pattern.get("potential_overpayment", 0)),
                confidence_score=float(pattern.get("confidence", 0.5)),
            ))

        return findings


class HistoricalContextBuilder:
    """Builds historical context for fraud detection."""

    @staticmethod
    def build_provider_context(
        provider_npi: str,
        claim_count_30d: int,
        avg_charge: float,
        denial_rate: float,
        specialty_peers_avg: float,
    ) -> str:
        """Build provider historical context."""
        return f"""
Provider History (NPI: {provider_npi}):
- Claims in last 30 days: {claim_count_30d}
- Average charge per claim: ${avg_charge:,.2f}
- Denial rate: {denial_rate:.1%}
- Specialty peers average charge: ${specialty_peers_avg:,.2f}
- Charge variance from peers: {((avg_charge - specialty_peers_avg) / specialty_peers_avg * 100):+.1f}%
"""

    @staticmethod
    def build_patient_context(
        member_id: str,
        claim_count_90d: int,
        unique_providers_90d: int,
        controlled_substance_rx: int,
        er_visits_90d: int,
    ) -> str:
        """Build patient historical context."""
        return f"""
Patient History (Member: {member_id}):
- Claims in last 90 days: {claim_count_90d}
- Unique providers visited: {unique_providers_90d}
- Controlled substance prescriptions: {controlled_substance_rx}
- ER visits in 90 days: {er_visits_90d}
"""
