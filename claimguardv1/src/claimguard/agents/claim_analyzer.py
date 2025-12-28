"""
Claim Analyzer Agent - Extracts and validates claim details.

This agent parses raw claim data, validates structure,
and prepares claims for fraud detection.
"""

from dataclasses import dataclass
from typing import Optional
import json
import os

from agno.agent import Agent
from agno.models.google import Gemini

from ..core.models import Claim, AuditFinding, RiskLevel, AnomalyType


ANALYZER_SYSTEM_PROMPT = """You are a medical claim analyzer specializing in healthcare billing.

Your role is to:
1. Parse and validate claim structure
2. Identify missing or malformed data
3. Extract key billing patterns
4. Flag obvious data quality issues

You understand:
- CPT (Current Procedural Terminology) codes
- ICD-10 diagnosis codes
- Healthcare billing modifiers
- Place of service codes
- Medical necessity requirements

When analyzing a claim, look for:
- Missing required fields
- Invalid code formats
- Inconsistent data (e.g., diagnosis not matching procedure)
- Unusual billing patterns

Output your analysis in structured JSON format."""


@dataclass
class AnalysisResult:
    """Result from claim analysis."""
    is_valid: bool
    data_quality_score: float  # 0-1
    missing_fields: list[str]
    warnings: list[str]
    extracted_patterns: dict
    raw_response: str


class ClaimAnalyzerAgent:
    """
    Agent that analyzes claims for structure and data quality.

    Uses LLM to perform deep analysis of claim content,
    identifying patterns and potential issues.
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
                name="ClaimAnalyzer",
                model=Gemini(id=self.model_id),
                instructions=ANALYZER_SYSTEM_PROMPT,
                markdown=False,
            )
        return self._agent

    def analyze(self, claim: Claim) -> AnalysisResult:
        """
        Analyze a claim for structure and data quality.

        Args:
            claim: The claim to analyze

        Returns:
            AnalysisResult with validation status and findings
        """
        prompt = f"""Analyze this medical claim for data quality and structural issues:

CLAIM DATA:
```json
{claim.to_json()}
```

Provide your analysis in this exact JSON format:
{{
    "is_valid": true/false,
    "data_quality_score": 0.0-1.0,
    "missing_fields": ["field1", "field2"],
    "warnings": ["warning1", "warning2"],
    "extracted_patterns": {{
        "primary_diagnosis_category": "category",
        "service_type": "type",
        "billing_complexity": "low/medium/high",
        "provider_specialty_match": true/false,
        "diagnosis_procedure_alignment": "aligned/partial/misaligned"
    }}
}}

Be thorough but concise. Focus on actionable findings."""

        agent = self._get_agent()
        response = agent.run(prompt)
        response_text = response.content if hasattr(response, 'content') else str(response)

        if self.debug:
            print(f"[ClaimAnalyzer] Raw response: {response_text}")

        try:
            # Extract JSON from response
            json_str = self._extract_json(response_text)
            data = json.loads(json_str)

            return AnalysisResult(
                is_valid=data.get("is_valid", True),
                data_quality_score=float(data.get("data_quality_score", 0.8)),
                missing_fields=data.get("missing_fields", []),
                warnings=data.get("warnings", []),
                extracted_patterns=data.get("extracted_patterns", {}),
                raw_response=response_text,
            )
        except json.JSONDecodeError:
            # Fallback if JSON parsing fails
            return AnalysisResult(
                is_valid=True,
                data_quality_score=0.5,
                missing_fields=[],
                warnings=["Failed to parse analyzer response"],
                extracted_patterns={},
                raw_response=response_text,
            )

    def _extract_json(self, text: str) -> str:
        """Extract JSON from text that might contain markdown code blocks."""
        # Try to find JSON in code blocks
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

        # Try to find raw JSON
        if "{" in text:
            start = text.find("{")
            # Find matching closing brace
            depth = 0
            for i, char in enumerate(text[start:], start):
                if char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        return text[start:i + 1]

        return text

    def to_findings(self, result: AnalysisResult, claim_id: str) -> list[AuditFinding]:
        """Convert analysis result to audit findings."""
        findings = []

        if result.missing_fields:
            findings.append(AuditFinding(
                finding_id=f"{claim_id}-ANA-001",
                anomaly_type=AnomalyType.MISSING_DOCUMENTATION,
                risk_level=RiskLevel.MEDIUM,
                description=f"Missing required fields: {', '.join(result.missing_fields)}",
                affected_lines=[],
                evidence=f"Data quality score: {result.data_quality_score:.2f}",
                recommendation="Complete missing claim information before processing",
                potential_savings=0,
                confidence_score=0.9,
            ))

        for warning in result.warnings:
            if "diagnosis" in warning.lower() and "procedure" in warning.lower():
                findings.append(AuditFinding(
                    finding_id=f"{claim_id}-ANA-002",
                    anomaly_type=AnomalyType.IMPOSSIBLE_COMBINATION,
                    risk_level=RiskLevel.HIGH,
                    description=warning,
                    affected_lines=[],
                    evidence="Detected by LLM analysis",
                    recommendation="Review diagnosis-procedure alignment",
                    potential_savings=0,
                    confidence_score=0.75,
                ))

        patterns = result.extracted_patterns
        if patterns.get("diagnosis_procedure_alignment") == "misaligned":
            findings.append(AuditFinding(
                finding_id=f"{claim_id}-ANA-003",
                anomaly_type=AnomalyType.IMPOSSIBLE_COMBINATION,
                risk_level=RiskLevel.HIGH,
                description="Diagnosis codes do not support billed procedures",
                affected_lines=[],
                evidence=f"Alignment: {patterns.get('diagnosis_procedure_alignment')}",
                recommendation="Request medical records for review",
                potential_savings=0,
                confidence_score=0.8,
            ))

        return findings
