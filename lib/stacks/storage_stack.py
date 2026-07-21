"""StorageStack — S3 buckets, DynamoDB tables, KMS keys.

Resources created (all names from config):
  - KMS Key-1 (documents): encrypts S3 + DynamoDB document tables
  - KMS Key-2 (logs): encrypts CloudWatch logs + query log archive
  - KMS Key-3 (PII vault): encrypts PII token values
  - S3: raw-docs bucket (document uploads)
  - S3: decision-docs bucket (decision letters)
  - S3: query-log-archive bucket (Glacier archive)
  - DynamoDB: Documents table
  - DynamoDB: Chunks table
  - DynamoDB: QueryLog table (TTL 90 days)
  - DynamoDB: QuerySessions table
  - DynamoDB: ApplicationStatus table
  - DynamoDB: ApplicationDecisionAudit table
  - DynamoDB: PII Vault table (token → encrypted value)
  - DynamoDB: Feedback table
"""

import aws_cdk as cdk
import aws_cdk.aws_dynamodb as dynamodb
import aws_cdk.aws_kms as kms
import aws_cdk.aws_s3 as s3
from constructs import Construct

from lib.config.app_config import AppConfig


class StorageStack(cdk.Stack):

    def __init__(self, scope: Construct, stack_id: str, *, config: AppConfig, **kwargs):
        super().__init__(scope, stack_id, **kwargs)
        self.config = config

        # ══════════════════ KMS KEYS ══════════════════
        self.kms_docs = kms.Key(
            self, "KmsKeyDocs",
            alias=f"alias/{config.prefix}-key-docs",
            description=f"{config.prefix} — documents encryption key",
            enable_key_rotation=True,
            removal_policy=config.removal_policy,
        )

        self.kms_logs = kms.Key(
            self, "KmsKeyLogs",
            alias=f"alias/{config.prefix}-key-logs",
            description=f"{config.prefix} — logs encryption key",
            enable_key_rotation=True,
            removal_policy=config.removal_policy,
        )

        self.kms_pii = kms.Key(
            self, "KmsKeyPii",
            alias=f"alias/{config.prefix}-key-pii",
            description=f"{config.prefix} — PII vault encryption key",
            enable_key_rotation=True,
            removal_policy=config.removal_policy,
        )

        # ══════════════════ S3 BUCKETS ══════════════════
        auto_delete = not config.is_production

        self.raw_docs_bucket = s3.Bucket(
            self, "RawDocsBucket",
            bucket_name=config.resource_name("raw-docs"),
            encryption=s3.BucketEncryption.KMS,
            encryption_key=self.kms_docs,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            versioned=True,
            removal_policy=config.removal_policy,
            auto_delete_objects=auto_delete,
            event_bridge_enabled=True,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="abort-incomplete-multipart",
                    abort_incomplete_multipart_upload_after=cdk.Duration.days(1),
                ),
                s3.LifecycleRule(
                    id="move-to-ia-30d",
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.INFREQUENT_ACCESS,
                            transition_after=cdk.Duration.days(30),
                        )
                    ],
                ),
            ],
        )

        self.decision_docs_bucket = s3.Bucket(
            self, "DecisionDocsBucket",
            bucket_name=config.resource_name("decision-docs"),
            encryption=s3.BucketEncryption.KMS,
            encryption_key=self.kms_docs,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            versioned=True,
            removal_policy=config.removal_policy,
            auto_delete_objects=auto_delete,
        )

        self.query_log_archive_bucket = s3.Bucket(
            self, "QueryLogArchiveBucket",
            bucket_name=config.resource_name("query-log-archive"),
            encryption=s3.BucketEncryption.KMS,
            encryption_key=self.kms_logs,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            removal_policy=config.removal_policy,
            auto_delete_objects=auto_delete,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="glacier-after-1d",
                    transitions=[
                        s3.Transition(
                            storage_class=s3.StorageClass.GLACIER,
                            transition_after=cdk.Duration.days(1),
                        )
                    ],
                ),
            ],
        )

        # ══════════════════ DYNAMODB TABLES ══════════════════

        # Documents metadata table
        self.documents_table = dynamodb.Table(
            self, "DocumentsTable",
            table_name=config.resource_name("documents"),
            partition_key=dynamodb.Attribute(name="doc_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_docs,
            point_in_time_recovery=True,
            removal_policy=config.removal_policy,
        )
        self.documents_table.add_global_secondary_index(
            index_name="by-status",
            partition_key=dynamodb.Attribute(name="status", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="uploaded_at", type=dynamodb.AttributeType.STRING),
        )

        # Chunks table
        self.chunks_table = dynamodb.Table(
            self, "ChunksTable",
            table_name=config.resource_name("chunks"),
            partition_key=dynamodb.Attribute(name="chunk_id", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="doc_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_docs,
            point_in_time_recovery=True,
            removal_policy=config.removal_policy,
        )

        # QueryLog table (TTL enabled)
        self.query_log_table = dynamodb.Table(
            self, "QueryLogTable",
            table_name=config.resource_name("query-log"),
            partition_key=dynamodb.Attribute(name="query_id", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="timestamp", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_logs,
            point_in_time_recovery=True,
            time_to_live_attribute="expires_at",
            stream=dynamodb.StreamViewType.OLD_IMAGE,
            removal_policy=config.removal_policy,
        )

        # QuerySessions table
        self.sessions_table = dynamodb.Table(
            self, "SessionsTable",
            table_name=config.resource_name("sessions"),
            partition_key=dynamodb.Attribute(name="session_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_logs,
            removal_policy=config.removal_policy,
        )

        # ApplicationStatus table
        self.app_status_table = dynamodb.Table(
            self, "AppStatusTable",
            table_name=config.resource_name("app-status"),
            partition_key=dynamodb.Attribute(name="application_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_docs,
            point_in_time_recovery=True,
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
            removal_policy=config.removal_policy,
        )

        # ApplicationDecisionAudit table
        self.audit_table = dynamodb.Table(
            self, "AuditTable",
            table_name=config.resource_name("decision-audit"),
            partition_key=dynamodb.Attribute(name="application_id", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="event_timestamp", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_docs,
            point_in_time_recovery=True,
            removal_policy=config.removal_policy,
        )

        # PII Vault table
        self.pii_vault_table = dynamodb.Table(
            self, "PiiVaultTable",
            table_name=config.resource_name("pii-vault"),
            partition_key=dynamodb.Attribute(name="token_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_pii,
            point_in_time_recovery=True,
            removal_policy=config.removal_policy,
        )
        self.pii_vault_table.add_global_secondary_index(
            index_name="by-value-hash",
            partition_key=dynamodb.Attribute(name="value_hash", type=dynamodb.AttributeType.STRING),
        )

        # Feedback table
        self.feedback_table = dynamodb.Table(
            self, "FeedbackTable",
            table_name=config.resource_name("feedback"),
            partition_key=dynamodb.Attribute(name="feedback_id", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="query_id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
            encryption_key=self.kms_logs,
            removal_policy=config.removal_policy,
        )

        # ══════════════════ OUTPUTS ══════════════════
        cdk.CfnOutput(self, "RawDocsBucketName", value=self.raw_docs_bucket.bucket_name)
        cdk.CfnOutput(self, "DecisionDocsBucketName", value=self.decision_docs_bucket.bucket_name)
        cdk.CfnOutput(self, "DocumentsTableName", value=self.documents_table.table_name)
        cdk.CfnOutput(self, "PiiVaultTableName", value=self.pii_vault_table.table_name)
        cdk.CfnOutput(self, "KmsDocsKeyArn", value=self.kms_docs.key_arn)
        cdk.CfnOutput(self, "KmsPiiKeyArn", value=self.kms_pii.key_arn)
