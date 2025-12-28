"""
Recommendation Agent - Synthesizes findings and generates action plans.

This agent takes all audit findings and generates comprehensive
recommendations for claim disposition.
"""

from dataclasses import dataclass
from typing import Optional
from datetime import datetime
import json

from agno.agent import Agent
from agno.models.google import Gemini

from ..core.models import Claim, AuditFinding, AuditResult, RiskLevel


RECOMMENDATION_PROMPT = """You are a senior healthcare claims auditor responsible for making final recommendations.

Your expertise includes:
1. Claim adjudication policies
2. Regulatory compliance (CMS, state requirements)
3. Medical necessity determination
4. Appeal likelihood assessment
5. Recovery optimization

Given audit findings, you must:
1. Synthesize all findings into a coherent assessment
2. Determine overall claim risk level
3. Recommend specific actions (pay, deny, pend for review, etc.)
4. Prioritize findings by impact
5. Calculate total potential savings

Consider:
- False positive rates for each finding type
- Provider relationship value
- Member satisfaction impact
- Regulatory audit implications
- Recovery probability

Output comprehensive recommendations in structured JSON format."""


@dataclass
class Recommendation:
    """Final recommendation for claim disposition."""
    disposition: str  # pay, deny, pend, partial_pay
    overall_risk: RiskLevel
    summary: str
    prioritized_actions: list[dict]
    total_potential_savings: float
    confidence: float
    raw_response: str


class RecommendationAgent:
    """
    Agent that synthesizes findings and generates recommendations.

    Takes all audit findings and produces actionable recommendations
    for claim disposition.
    """

    def __init__(
        self,
        model_id: str = "gemini-2.5-pro",  # Use pro for final recommendations
        debug: bool = False,
    ):
        self.model_id = model_id
        self.debug = debug
        self._agent: Optional[Agent] = None

    def _get_agent(self) -> Agent:
        """Lazy initialization of the agent."""
        if self._agent is None:
            self._agent = Agent(
                name="RecommendationEngine",
                model=Gemini(id=self.model_id),
                instructions=RECOMMENDATION_PROMPT,
                markdown=False,
            )
        return self._agent

    def recommend(
        self,
        claim: Claim,
        findings: list[AuditFinding],
    ) -> Recommendation:
        """
        Generate final recommendations based on all findings.

        Args:
            claim: The original claim
            findings: All audit findings from various sources

        Returns:
            Recommendation with disposition and action plan
        """
        findings_json = json.dumps(
            [f.to_dict() for f in findings],
            indent=2,
        )

        prompt = f"""Based on the following claim and audit findings, provide final recommendations:

CLAIM SUMMARY:
- Claim ID: {claim.claim_id}
- Provider: {claim.provider.name} ({claim.provider.specialty})
- Patient: {claim.patient.first_name} {claim.patient.last_name}, Age {claim.patient.age}
- Service Date: {claim.service_date}
- Total Charged: ${claim.total_charged:,.2f}
- Line Items: {claim.line_count}

AUDIT FINDINGS:
```json
{findings_json}
```

Provide your recommendation in this exact JSON format:
{{
    "disposition": "pay|deny|pend|partial_pay",
    "overall_risk": "low|medium|high|critical",
    "summary": "concise summary of decision rationale",
    "prioritized_actions": [
        {{
            "priority": 1,
            "action": "specific action to take",
            "reason": "why this action",
            "expected_outcome": "what will happen",
            "owner": "claims_processor|medical_review|siu|provider_relations"
        }}
    ],
    "total_potential_savings": 0.00,
    "confidence": 0.0-1.0,
    "additional_notes": "any other relevant information"
}}

Be decisive and action-oriented. Consider both financial impact and operational feasibility."""

        agent = self._get_agent()
        response = agent.run(prompt)
        response_text = response.content if hasattr(response, 'content') else str(response)

        if self.debug:
            print(f"[RecommendationAgent] Raw response: {response_text}")

        try:
            json_str = self._extract_json(response_text)
            data = json.loads(json_str)

            RISK_LEVEL_MAP = {
                "low": RiskLevel.LOW,
                "medium": RiskLevel.MEDIUM,
                "high": RiskLevel.HIGH,
                "critical": RiskLevel.CRITICAL,
            }

            return Recommendation(
                disposition=data.get("disposition", "pend"),
                overall_risk=RISK_LEVEL_MAP.get(
                    data.get("overall_risk", "medium"),
                    RiskLevel.MEDIUM,
                ),
                summary=data.get("summary", "Review required"),
                prioritized_actions=data.get("prioritized_actions", []),
                total_potential_savings=float(data.get("total_potential_savings", 0)),
                confidence=float(data.get("confidence", 0.5)),
                raw_response=response_text,
            )
        except json.JSONDecodeError:
            # Fallback - calculate from findings
            total_savings = sum(f.potential_savings for f in findings)
            max_risk = max(
                (f.risk_level for f in findings),
                default=RiskLevel.LOW,
                key=lambda r: list(RiskLevel).index(r),
            )

            return Recommendation(
                disposition="pend",
                overall_risk=max_risk,
                summary="Automated recommendation failed - manual review required",
                prioritized_actions=[
                    {
                        "priority": 1,
                        "action": "Manual review of all findings",
                        "reason": "AI recommendation failed",
                        "expected_outcome": "Human determination",
                        "owner": "medical_review",
                    }
                ],
                total_potential_savings=total_savings,
                confidence=0.3,
                raw_response=response_text,
            )

    def _extract_json(self, text: str) -> str:
        """Extract JSON from text."""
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

    def to_audit_result(
        self,
        claim: Claim,
        findings: list[AuditFinding],
        recommendation: Recommendation,
    ) -> AuditResult:
        """Convert recommendation to final audit result."""
        return AuditResult(
            claim_id=claim.claim_id,
            audit_timestamp=datetime.now(),
            findings=findings,
            overall_risk=recommendation.overall_risk,
            total_potential_savings=recommendation.total_potential_savings,
            recommendation=recommendation.summary,
            audited_by="claimguard-v0.1",
        )
