# ClaimGuard

**Multi-Agent AI System for Medical Claim Auditing & Fraud Detection**

ClaimGuard is an intelligent claims auditing platform that combines deterministic rule engines with AI-powered analysis to detect billing anomalies, identify fraud patterns, and generate actionable recommendations for healthcare payers.

![Python](https://img.shields.io/badge/python-3.9+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Status](https://img.shields.io/badge/status-alpha-orange.svg)

## Features

- **Multi-Agent Architecture**: Specialized AI agents for claim analysis, fraud detection, and recommendation generation
- **Rule-Based Detection**: 7+ built-in audit rules for common billing anomalies
- **AI-Powered Analysis**: LLM-based pattern recognition for complex fraud schemes
- **Interactive Dashboard**: Streamlit-based UI for claim review and batch processing
- **Extensible Framework**: Easy to add custom rules and detection logic

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         ClaimGuard                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────┐ │
│  │   Claims    │───▶│  Audit      │───▶│  Audit Results      │ │
│  │   Input     │    │  Team       │    │  & Recommendations  │ │
│  └─────────────┘    └──────┬──────┘    └─────────────────────┘ │
│                            │                                    │
│              ┌─────────────┼─────────────┐                     │
│              ▼             ▼             ▼                     │
│  ┌───────────────┐ ┌───────────────┐ ┌───────────────┐        │
│  │  Rule Engine  │ │Claim Analyzer │ │Fraud Detector │        │
│  │ (Deterministic)│ │   (AI Agent)  │ │  (AI Agent)   │        │
│  └───────────────┘ └───────────────┘ └───────────────┘        │
│              │             │             │                     │
│              └─────────────┼─────────────┘                     │
│                            ▼                                    │
│                 ┌───────────────────┐                          │
│                 │  Recommendation   │                          │
│                 │     Agent         │                          │
│                 └───────────────────┘                          │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Components

| Component | Purpose | Technology |
|-----------|---------|------------|
| **Rule Engine** | Fast, deterministic detection of known patterns | Python business rules |
| **Claim Analyzer** | Structure validation, data quality assessment | Gemini 2.5 Flash |
| **Fraud Detector** | Complex fraud pattern recognition | Gemini 2.5 Flash |
| **Recommendation Agent** | Synthesize findings into actions | Gemini 2.5 Pro |

## Detected Anomaly Types

| Type | Description | Detection Method |
|------|-------------|------------------|
| `EXCESSIVE_CHARGES` | Charges >3x allowed amounts | Rule Engine |
| `UNBUNDLING` | Separately billed bundled procedures | Rule Engine |
| `IMPOSSIBLE_COMBINATION` | Mutually exclusive procedures | Rule Engine + AI |
| `FREQUENCY_ABUSE` | Unusual service unit counts | Rule Engine |
| `UPCODING` | Billing higher-cost services | AI Agent |
| `PHANTOM_BILLING` | Services never rendered | AI Agent |
| `DUPLICATE_CLAIM` | Same claim submitted multiple times | Rule Engine |
| `MODIFIER_ABUSE` | Excessive payment-increasing modifiers | Rule Engine |
| `DATE_MISMATCH` | Late submissions, backdating | Rule Engine |

## Quick Start

### Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/claimguard.git
cd claimguard

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment
cp .env.example .env
# Edit .env and add your GOOGLE_API_KEY
```

### Run the Dashboard

```bash
streamlit run app.py
```

Navigate to `http://localhost:8501` in your browser.

### Run Example Script

```bash
python examples/basic_audit.py
```

## Usage

### Python API

```python
from datetime import date
from src.claimguard.core.models import Claim, ClaimLine, Provider, Patient
from src.claimguard.agents.audit_team import AuditTeam, AuditConfig

# Create a claim
claim = Claim(
    claim_id="CLM-001",
    patient=Patient(
        member_id="MBR-001",
        first_name="John",
        last_name="Doe",
        date_of_birth=date(1980, 1, 1),
        gender="M",
    ),
    provider=Provider(
        npi="1234567890",
        name="Dr. Smith",
        specialty="Internal Medicine",
    ),
    service_date=date(2024, 11, 1),
    submission_date=date(2024, 11, 15),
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

# Quick audit (rules only)
team = AuditTeam()
result = team.quick_audit(claim)
print(f"Risk: {result.overall_risk.value}")
print(f"Findings: {result.finding_count}")

# Full audit (with AI)
config = AuditConfig(
    enable_rule_engine=True,
    enable_ai_analysis=True,
    enable_fraud_detection=True,
)
team = AuditTeam(config)
result = team.audit(claim)
print(result.summary())
```

### Batch Processing

```python
import json
from src.claimguard.core.models import Claim
from src.claimguard.agents.audit_team import AuditTeam

# Load claims from JSON
with open("data/sample_claims.json") as f:
    claims_data = json.load(f)

claims = [Claim.from_dict(c) for c in claims_data]

# Batch audit
team = AuditTeam()
results = team.audit_batch(claims)

# Get statistics
stats = team.get_audit_stats(results)
print(f"Total claims: {stats['total_claims_audited']}")
print(f"Critical claims: {stats['critical_claims']}")
print(f"Potential savings: ${stats['total_potential_savings']:,.2f}")
```

## Configuration

| Environment Variable | Description | Default |
|---------------------|-------------|---------|
| `GOOGLE_API_KEY` | API key for Gemini models | Required |
| `CLAIMGUARD_ANALYZER_MODEL` | Model for claim analysis | `gemini-2.5-flash` |
| `CLAIMGUARD_FRAUD_MODEL` | Model for fraud detection | `gemini-2.5-flash` |
| `CLAIMGUARD_RECOMMENDATION_MODEL` | Model for recommendations | `gemini-2.5-pro` |
| `CLAIMGUARD_ENABLE_RULES` | Enable rule engine | `true` |
| `CLAIMGUARD_ENABLE_AI` | Enable AI analysis | `true` |
| `CLAIMGUARD_ENABLE_FRAUD` | Enable fraud detection | `true` |
| `CLAIMGUARD_DEBUG` | Enable debug output | `false` |

## Adding Custom Rules

```python
from src.claimguard.core.rules import RuleEngine, AuditRule
from src.claimguard.core.models import Claim, AuditFinding, AnomalyType, RiskLevel

def check_weekend_surgery(claim: Claim) -> Optional[AuditFinding]:
    """Flag surgeries performed on weekends."""
    if claim.service_date.weekday() >= 5:  # Saturday or Sunday
        surgical_codes = [l for l in claim.lines if l.cpt_code.startswith("2")]
        if surgical_codes:
            return AuditFinding(
                finding_id=f"{claim.claim_id}-WKD-001",
                anomaly_type=AnomalyType.DATE_MISMATCH,
                risk_level=RiskLevel.MEDIUM,
                description="Surgical procedure billed on weekend",
                affected_lines=[l.line_number for l in surgical_codes],
                evidence=f"Service date: {claim.service_date.strftime('%A')}",
                recommendation="Verify service date accuracy",
                confidence_score=0.85,
            )
    return None

# Add to engine
engine = RuleEngine()
engine.add_rule(AuditRule(
    rule_id="CUSTOM-001",
    name="Weekend Surgery",
    description="Detect surgeries billed on weekends",
    anomaly_type=AnomalyType.DATE_MISMATCH,
    check_fn=check_weekend_surgery,
))
```

## Project Structure

```
claimguard/
├── src/claimguard/
│   ├── core/
│   │   ├── models.py      # Data models (Claim, Patient, Provider, etc.)
│   │   └── rules.py       # Rule engine and built-in rules
│   ├── agents/
│   │   ├── audit_team.py      # Multi-agent orchestration
│   │   ├── claim_analyzer.py  # AI claim analysis
│   │   ├── fraud_detector.py  # AI fraud detection
│   │   └── recommendation_agent.py  # Final recommendations
│   └── config/
│       └── settings.py    # Configuration management
├── examples/
│   └── basic_audit.py     # Usage example
├── data/
│   └── sample_claims.json # Demo claims
├── app.py                 # Streamlit dashboard
├── requirements.txt
└── README.md
```

## Performance

| Audit Mode | Speed | Accuracy | Use Case |
|------------|-------|----------|----------|
| Quick (Rules Only) | ~10ms/claim | High for known patterns | Batch processing |
| Full (with AI) | ~5-10s/claim | Comprehensive | Detailed review |

## Healthcare Compliance

ClaimGuard is designed to support compliance with:
- CMS billing guidelines
- HIPAA data handling (when deployed appropriately)
- Commercial payer policies
- State-specific requirements

**Note**: This is an audit assistance tool. All recommendations should be reviewed by qualified professionals before taking action.

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

Contributions welcome! Please read our contributing guidelines before submitting PRs.

---

Built with [Agno](https://github.com/agno-ai/agno) | Powered by [Google Gemini](https://ai.google.dev/)
