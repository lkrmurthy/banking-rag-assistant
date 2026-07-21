"""Application configuration — single source of truth for all naming.

Usage:
    config = AppConfig.from_env()
    bucket_name = config.resource_name("raw-docs")    # → "tmx-dev-raw-docs"
    stack_name  = config.stack_name("Storage")        # → "TMX-DEV-Storage"
    lambda_name = config.resource_name("chunking-fn") # → "tmx-dev-chunking-fn"

Rules:
    - All resource names: {company_code}-{instance_name}-{suffix} (lowercase)
    - All stack names:    {COMPANY_CODE}-{INSTANCE_NAME}-{Suffix} (mixed case)
    - Change ONLY the .env file between instances
    - No code changes required for DEV → TST → PROD
"""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class AppConfig:
    """Immutable configuration loaded from environment variables."""

    # Identity
    company_code: str       # e.g. "TMX"
    instance_name: str      # e.g. "DEV", "TST", "PROD"

    # AWS
    aws_account: str
    aws_region: str

    # Models
    embedding_model_id: str
    llm_model_id: str

    # OpenSearch
    opensearch_max_ocu: int

    # Scaling
    embedding_concurrency: int
    ingestion_batch_size: int

    # Cost
    daily_budget_alert: int

    # Notifications
    admin_email: str

    # Cognito
    token_expiry_minutes: int

    # ── Derived helpers ───────────────────────────────────────────────────────

    @property
    def prefix(self) -> str:
        """Lowercase prefix for resource names: 'tmx-dev'"""
        return f"{self.company_code}-{self.instance_name}".lower()

    @property
    def is_production(self) -> bool:
        return self.instance_name.upper() == "PROD"

    def resource_name(self, suffix: str) -> str:
        """Generate a resource name: 'tmx-dev-raw-docs'"""
        return f"{self.prefix}-{suffix}"

    def stack_name(self, suffix: str) -> str:
        """Generate a stack name: 'TMX-DEV-Storage'"""
        return f"{self.company_code.upper()}-{self.instance_name.upper()}-{suffix}"

    @property
    def removal_policy(self):
        """RETAIN for PROD, DESTROY for everything else."""
        import aws_cdk as cdk
        return cdk.RemovalPolicy.RETAIN if self.is_production else cdk.RemovalPolicy.DESTROY

    def lambda_env(self, **extra) -> dict:
        """Base environment variables injected into every Lambda."""
        base = {
            "COMPANY_CODE": self.company_code,
            "INSTANCE_NAME": self.instance_name,
            "RESOURCE_PREFIX": self.prefix,
            "EMBEDDING_MODEL_ID": self.embedding_model_id,
            "LLM_MODEL_ID": self.llm_model_id,
            "AWS_REGION_NAME": self.aws_region,
        }
        base.update(extra)
        return base

    # ── Factory ───────────────────────────────────────────────────────────────

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Load config from environment variables (or .env file)."""
        return cls(
            company_code=os.environ.get("COMPANY_CODE", "TMX"),
            instance_name=os.environ.get("INSTANCE_NAME", "DEV"),
            aws_account=os.environ.get("AWS_ACCOUNT", ""),
            aws_region=os.environ.get("AWS_REGION", "us-east-1"),
            embedding_model_id=os.environ.get(
                "EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0"
            ),
            llm_model_id=os.environ.get(
                "LLM_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0"
            ),
            opensearch_max_ocu=int(os.environ.get("OPENSEARCH_MAX_OCU", "4")),
            embedding_concurrency=int(os.environ.get("EMBEDDING_CONCURRENCY", "50")),
            ingestion_batch_size=int(os.environ.get("INGESTION_BATCH_SIZE", "1")),
            daily_budget_alert=int(os.environ.get("DAILY_BUDGET_ALERT", "30")),
            admin_email=os.environ.get("ADMIN_EMAIL", "admin@example.com"),
            token_expiry_minutes=int(os.environ.get("TOKEN_EXPIRY_MINUTES", "15")),
        )
