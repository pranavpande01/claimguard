"""
Settings configuration for ClaimGuard.

Loads configuration from environment variables with sensible defaults.
"""

from dataclasses import dataclass, field
from typing import Optional
import os

from dotenv import load_dotenv


@dataclass
class Settings:
    """Application settings loaded from environment."""

    # API Keys
    google_api_key: str = ""

    # Model Configuration
    analyzer_model: str = "gemini-2.5-flash"
    fraud_model: str = "gemini-2.5-flash"
    recommendation_model: str = "gemini-2.5-pro"

    # Feature Flags
    enable_rule_engine: bool = True
    enable_ai_analysis: bool = True
    enable_fraud_detection: bool = True

    # Performance
    max_concurrent_audits: int = 5

    # Debug
    debug: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        """Load settings from environment variables."""
        load_dotenv()

        return cls(
            google_api_key=os.getenv("GOOGLE_API_KEY", ""),
            analyzer_model=os.getenv("CLAIMGUARD_ANALYZER_MODEL", "gemini-2.5-flash"),
            fraud_model=os.getenv("CLAIMGUARD_FRAUD_MODEL", "gemini-2.5-flash"),
            recommendation_model=os.getenv("CLAIMGUARD_RECOMMENDATION_MODEL", "gemini-2.5-pro"),
            enable_rule_engine=os.getenv("CLAIMGUARD_ENABLE_RULES", "true").lower() == "true",
            enable_ai_analysis=os.getenv("CLAIMGUARD_ENABLE_AI", "true").lower() == "true",
            enable_fraud_detection=os.getenv("CLAIMGUARD_ENABLE_FRAUD", "true").lower() == "true",
            max_concurrent_audits=int(os.getenv("CLAIMGUARD_MAX_CONCURRENT", "5")),
            debug=os.getenv("CLAIMGUARD_DEBUG", "false").lower() == "true",
        )

    def validate(self) -> list[str]:
        """Validate settings and return list of errors."""
        errors = []

        if not self.google_api_key:
            errors.append("GOOGLE_API_KEY is required")

        if self.max_concurrent_audits < 1:
            errors.append("max_concurrent_audits must be at least 1")

        return errors
