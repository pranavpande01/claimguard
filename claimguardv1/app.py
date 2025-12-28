"""
ClaimGuard - Streamlit Dashboard

Interactive web interface for claim auditing and fraud detection.
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import date, datetime
import json
import os

from src.claimguard.core.models import (
    Claim, ClaimLine, Provider, Patient,
    AuditResult, RiskLevel, AnomalyType,
)
from src.claimguard.core.rules import RuleEngine
from src.claimguard.agents.audit_team import AuditTeam, AuditConfig

# Page config
st.set_page_config(
    page_title="ClaimGuard - AI Claim Auditor",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        color: #1E3A5F;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #666;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.5rem;
        border-radius: 10px;
        color: white;
    }
    .risk-critical { color: #FF4136; font-weight: bold; }
    .risk-high { color: #FF851B; font-weight: bold; }
    .risk-medium { color: #FFDC00; font-weight: bold; }
    .risk-low { color: #2ECC40; font-weight: bold; }
    .finding-card {
        background: #f8f9fa;
        padding: 1rem;
        border-radius: 8px;
        margin: 0.5rem 0;
        border-left: 4px solid #667eea;
    }
</style>
""", unsafe_allow_html=True)


def get_risk_color(risk: RiskLevel) -> str:
    """Get color for risk level."""
    colors = {
        RiskLevel.LOW: "#2ECC40",
        RiskLevel.MEDIUM: "#FFDC00",
        RiskLevel.HIGH: "#FF851B",
        RiskLevel.CRITICAL: "#FF4136",
    }
    return colors.get(risk, "#666")


def create_sample_claim() -> Claim:
    """Create a sample claim for demo purposes."""
    return Claim(
        claim_id="CLM-2024-00001",
        patient=Patient(
            member_id="MBR-123456",
            first_name="John",
            last_name="Smith",
            date_of_birth=date(1975, 5, 15),
            gender="M",
            plan_type="PPO",
        ),
        provider=Provider(
            npi="1234567890",
            name="Dr. Jane Wilson",
            specialty="Internal Medicine",
            tax_id="12-3456789",
            address="123 Medical Center Dr",
            state="CA",
        ),
        service_date=date(2024, 11, 15),
        submission_date=date(2024, 11, 20),
        lines=[
            ClaimLine(
                line_number=1,
                cpt_code="99214",
                cpt_description="Office visit, established patient, moderate complexity",
                icd10_codes=["J06.9", "R05"],
                units=1,
                charged_amount=185.00,
                allowed_amount=125.00,
                modifier=None,
                place_of_service="11",
            ),
            ClaimLine(
                line_number=2,
                cpt_code="36415",
                cpt_description="Venipuncture for blood draw",
                icd10_codes=["J06.9"],
                units=1,
                charged_amount=35.00,
                allowed_amount=15.00,
                modifier=None,
                place_of_service="11",
            ),
            ClaimLine(
                line_number=3,
                cpt_code="85025",
                cpt_description="Complete blood count with differential",
                icd10_codes=["J06.9"],
                units=1,
                charged_amount=95.00,
                allowed_amount=45.00,
                modifier=None,
                place_of_service="11",
            ),
        ],
        total_charged=315.00,
        claim_type="professional",
        status="pending",
    )


def create_suspicious_claim() -> Claim:
    """Create a suspicious claim with multiple red flags."""
    return Claim(
        claim_id="CLM-2024-00002",
        patient=Patient(
            member_id="MBR-789012",
            first_name="Alice",
            last_name="Johnson",
            date_of_birth=date(1990, 8, 22),
            gender="F",
            plan_type="HMO",
        ),
        provider=Provider(
            npi="9876543210",
            name="Dr. Robert Brown",
            specialty="Orthopedics",
            tax_id="98-7654321",
            address="456 Surgical Plaza",
            state="TX",
        ),
        service_date=date(2024, 6, 10),
        submission_date=date(2024, 11, 25),  # Late submission
        lines=[
            ClaimLine(
                line_number=1,
                cpt_code="99215",
                cpt_description="Office visit, established patient, high complexity",
                icd10_codes=["M17.11"],
                units=1,
                charged_amount=450.00,  # Excessive
                allowed_amount=150.00,
                modifier="25",
                place_of_service="11",
            ),
            ClaimLine(
                line_number=2,
                cpt_code="27447",
                cpt_description="Total knee replacement",
                icd10_codes=["M17.11"],
                units=1,
                charged_amount=35000.00,
                allowed_amount=18000.00,
                modifier=None,
                place_of_service="21",
            ),
            ClaimLine(
                line_number=3,
                cpt_code="27446",  # Partial knee - impossible with total
                cpt_description="Partial knee replacement",
                icd10_codes=["M17.11"],
                units=1,
                charged_amount=25000.00,
                allowed_amount=15000.00,
                modifier="59",
                place_of_service="21",
            ),
            ClaimLine(
                line_number=4,
                cpt_code="97110",
                cpt_description="Therapeutic exercises",
                icd10_codes=["M17.11"],
                units=8,  # Excessive units
                charged_amount=800.00,
                allowed_amount=320.00,
                modifier=None,
                place_of_service="21",
            ),
        ],
        total_charged=61250.00,
        claim_type="professional",
        status="pending",
    )


def main():
    """Main application."""

    # Header
    st.markdown('<p class="main-header">🛡️ ClaimGuard</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="sub-header">AI-Powered Medical Claim Auditing & Fraud Detection</p>',
        unsafe_allow_html=True,
    )

    # Sidebar
    with st.sidebar:
        st.header("⚙️ Configuration")

        enable_rules = st.checkbox("Enable Rule Engine", value=True)
        enable_ai = st.checkbox("Enable AI Analysis", value=True)
        enable_fraud = st.checkbox("Enable Fraud Detection", value=True)
        debug_mode = st.checkbox("Debug Mode", value=False)

        st.divider()

        st.header("📊 Quick Stats")
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Claims Today", "47")
        with col2:
            st.metric("Flagged", "8")

        st.divider()

        st.markdown("### About")
        st.markdown("""
        ClaimGuard uses multi-agent AI to:
        - Detect billing anomalies
        - Identify fraud patterns
        - Generate audit recommendations
        - Calculate potential savings
        """)

    # Main content tabs
    tab1, tab2, tab3, tab4 = st.tabs([
        "🔍 Audit Claim",
        "📋 Batch Processing",
        "📈 Analytics",
        "📚 Rule Library",
    ])

    # Tab 1: Single Claim Audit
    with tab1:
        st.header("Single Claim Audit")

        col1, col2 = st.columns([1, 1])

        with col1:
            st.subheader("Select Demo Claim")

            demo_option = st.radio(
                "Choose a demo claim:",
                ["Normal Claim", "Suspicious Claim", "Enter Custom JSON"],
                horizontal=True,
            )

            if demo_option == "Normal Claim":
                claim = create_sample_claim()
            elif demo_option == "Suspicious Claim":
                claim = create_suspicious_claim()
            else:
                custom_json = st.text_area(
                    "Paste claim JSON:",
                    height=300,
                    placeholder="Paste valid claim JSON here...",
                )
                if custom_json:
                    try:
                        claim = Claim.from_json(custom_json)
                    except Exception as e:
                        st.error(f"Invalid JSON: {e}")
                        claim = None
                else:
                    claim = None

            if claim:
                st.subheader("Claim Details")

                st.markdown(f"""
                **Claim ID:** `{claim.claim_id}`

                **Patient:** {claim.patient.first_name} {claim.patient.last_name} (Age: {claim.patient.age})

                **Provider:** {claim.provider.name} - {claim.provider.specialty}

                **Service Date:** {claim.service_date}

                **Total Charged:** ${claim.total_charged:,.2f}
                """)

                # Line items table
                lines_data = []
                for line in claim.lines:
                    lines_data.append({
                        "Line": line.line_number,
                        "CPT": line.cpt_code,
                        "Description": line.cpt_description[:40] + "...",
                        "Units": line.units,
                        "Charged": f"${line.charged_amount:,.2f}",
                        "Modifier": line.modifier or "-",
                    })

                st.dataframe(
                    pd.DataFrame(lines_data),
                    use_container_width=True,
                    hide_index=True,
                )

        with col2:
            st.subheader("Audit Results")

            if claim:
                if st.button("🚀 Run Audit", type="primary", use_container_width=True):
                    with st.spinner("Running multi-agent audit..."):
                        # Check for API key
                        if not os.getenv("GOOGLE_API_KEY") and (enable_ai or enable_fraud):
                            st.warning("⚠️ GOOGLE_API_KEY not set. Running rule-based audit only.")
                            enable_ai = False
                            enable_fraud = False

                        config = AuditConfig(
                            enable_rule_engine=enable_rules,
                            enable_ai_analysis=enable_ai and bool(os.getenv("GOOGLE_API_KEY")),
                            enable_fraud_detection=enable_fraud and bool(os.getenv("GOOGLE_API_KEY")),
                            debug=debug_mode,
                        )

                        team = AuditTeam(config)

                        if enable_ai or enable_fraud:
                            result = team.audit(claim)
                        else:
                            result = team.quick_audit(claim)

                    # Store in session state
                    st.session_state["last_result"] = result

                # Display results
                if "last_result" in st.session_state:
                    result = st.session_state["last_result"]

                    # Risk badge
                    risk_color = get_risk_color(result.overall_risk)
                    st.markdown(
                        f"""
                        <div style="background: {risk_color}20; border: 2px solid {risk_color};
                                    padding: 1rem; border-radius: 10px; text-align: center;">
                            <h2 style="color: {risk_color}; margin: 0;">
                                {result.overall_risk.value.upper()} RISK
                            </h2>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    st.markdown("")

                    # Metrics
                    m1, m2, m3 = st.columns(3)
                    with m1:
                        st.metric("Findings", result.finding_count)
                    with m2:
                        st.metric("Potential Savings", f"${result.total_potential_savings:,.2f}")
                    with m3:
                        st.metric("Critical", "Yes" if result.has_critical_findings else "No")

                    # Findings list
                    if result.findings:
                        st.subheader("Detailed Findings")

                        for finding in result.findings:
                            with st.expander(
                                f"{'🔴' if finding.risk_level == RiskLevel.CRITICAL else '🟠' if finding.risk_level == RiskLevel.HIGH else '🟡' if finding.risk_level == RiskLevel.MEDIUM else '🟢'} {finding.anomaly_type.value.replace('_', ' ').title()}",
                                expanded=finding.risk_level in [RiskLevel.CRITICAL, RiskLevel.HIGH],
                            ):
                                st.markdown(f"**{finding.description}**")
                                st.markdown(f"*Evidence:* {finding.evidence}")
                                st.markdown(f"*Recommendation:* {finding.recommendation}")

                                if finding.potential_savings > 0:
                                    st.markdown(f"*Potential Savings:* ${finding.potential_savings:,.2f}")

                                st.progress(finding.confidence_score, text=f"Confidence: {finding.confidence_score:.0%}")
                    else:
                        st.success("✅ No issues found - claim appears clean!")

                    # Summary
                    st.subheader("Recommendation")
                    st.info(result.recommendation)

    # Tab 2: Batch Processing
    with tab2:
        st.header("Batch Claim Processing")

        uploaded_file = st.file_uploader(
            "Upload claims JSON file",
            type=["json"],
            help="Upload a JSON file containing an array of claims",
        )

        if uploaded_file:
            try:
                claims_data = json.load(uploaded_file)
                if isinstance(claims_data, list):
                    st.success(f"Loaded {len(claims_data)} claims")

                    if st.button("🚀 Process All Claims", type="primary"):
                        progress = st.progress(0)
                        results = []

                        config = AuditConfig(
                            enable_rule_engine=enable_rules,
                            enable_ai_analysis=False,  # Use quick mode for batch
                            enable_fraud_detection=False,
                        )
                        team = AuditTeam(config)

                        for i, claim_dict in enumerate(claims_data):
                            claim = Claim.from_dict(claim_dict)
                            result = team.quick_audit(claim)
                            results.append(result)
                            progress.progress((i + 1) / len(claims_data))

                        st.session_state["batch_results"] = results

                        # Show summary
                        stats = team.get_audit_stats(results)

                        col1, col2, col3, col4 = st.columns(4)
                        with col1:
                            st.metric("Claims Audited", stats["total_claims_audited"])
                        with col2:
                            st.metric("Total Findings", stats["total_findings"])
                        with col3:
                            st.metric("Critical Claims", stats["critical_claims"])
                        with col4:
                            st.metric("Potential Savings", f"${stats['total_potential_savings']:,.2f}")

            except json.JSONDecodeError:
                st.error("Invalid JSON file")
        else:
            st.info("Upload a JSON file with claims to process in batch")

            # Show sample format
            with st.expander("📄 Sample JSON Format"):
                sample = [create_sample_claim().to_dict()]
                st.json(sample)

    # Tab 3: Analytics
    with tab3:
        st.header("Analytics Dashboard")

        # Demo data for analytics
        risk_data = {
            "Risk Level": ["Low", "Medium", "High", "Critical"],
            "Count": [45, 28, 12, 5],
        }

        anomaly_data = {
            "Anomaly Type": [
                "Excessive Charges",
                "Unbundling",
                "Frequency Abuse",
                "Modifier Abuse",
                "Date Mismatch",
                "Impossible Combo",
            ],
            "Count": [23, 18, 15, 12, 8, 4],
        }

        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Risk Distribution")
            fig = px.pie(
                risk_data,
                values="Count",
                names="Risk Level",
                color="Risk Level",
                color_discrete_map={
                    "Low": "#2ECC40",
                    "Medium": "#FFDC00",
                    "High": "#FF851B",
                    "Critical": "#FF4136",
                },
            )
            fig.update_layout(showlegend=True)
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            st.subheader("Anomaly Types")
            fig = px.bar(
                anomaly_data,
                x="Anomaly Type",
                y="Count",
                color="Count",
                color_continuous_scale="Reds",
            )
            fig.update_layout(showlegend=False)
            st.plotly_chart(fig, use_container_width=True)

        # Trend line
        st.subheader("Audit Trends (Last 30 Days)")

        dates = pd.date_range(end=datetime.now(), periods=30).tolist()
        import random
        trend_data = pd.DataFrame({
            "Date": dates,
            "Claims Audited": [random.randint(40, 80) for _ in range(30)],
            "Issues Found": [random.randint(5, 25) for _ in range(30)],
            "Savings ($K)": [random.randint(10, 50) for _ in range(30)],
        })

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=trend_data["Date"],
            y=trend_data["Claims Audited"],
            name="Claims Audited",
            line=dict(color="#667eea"),
        ))
        fig.add_trace(go.Scatter(
            x=trend_data["Date"],
            y=trend_data["Issues Found"],
            name="Issues Found",
            line=dict(color="#FF851B"),
        ))
        fig.update_layout(
            xaxis_title="Date",
            yaxis_title="Count",
            hovermode="x unified",
        )
        st.plotly_chart(fig, use_container_width=True)

    # Tab 4: Rule Library
    with tab4:
        st.header("Audit Rule Library")

        rule_engine = RuleEngine()
        rules = rule_engine.get_rules_summary()

        st.markdown(f"**{len(rules)} rules loaded**")

        for rule in rules:
            with st.expander(f"{'🟢' if rule['enabled'] else '⚪'} {rule['name']}"):
                st.markdown(f"**ID:** `{rule['rule_id']}`")
                st.markdown(f"**Description:** {rule['description']}")
                st.markdown(f"**Anomaly Type:** `{rule['anomaly_type']}`")
                st.markdown(f"**Priority:** {rule['priority']}")
                st.markdown(f"**Status:** {'Enabled' if rule['enabled'] else 'Disabled'}")


if __name__ == "__main__":
    main()
