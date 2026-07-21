"""ApiStack — Cognito, API Gateway, Query Lambda, Guardrails config.

Endpoints:
  POST /documents   → Document upload (pre-signed URL generation)
  POST /query       → RAG query pipeline
  POST /sessions    → Start conversation session
  POST /feedback    → Submit answer feedback
  GET  /applications/{id}/status → Loan decision status
  GET  /admin/usage → Admin metrics
"""

import aws_cdk as cdk
import aws_cdk.aws_apigateway as apigw
import aws_cdk.aws_cognito as cognito
import aws_cdk.aws_iam as iam
import aws_cdk.aws_lambda as lambda_
from constructs import Construct

from lib.config.app_config import AppConfig
from lib.stacks.storage_stack import StorageStack
from lib.stacks.vector_stack import VectorStack


class ApiStack(cdk.Stack):

    def __init__(
        self, scope: Construct, stack_id: str, *,
        config: AppConfig,
        storage: StorageStack,
        vector: VectorStack,
        **kwargs,
    ):
        super().__init__(scope, stack_id, **kwargs)

        # ══════════════════ COGNITO USER POOL ══════════════════
        self.user_pool = cognito.UserPool(
            self, "UserPool",
            user_pool_name=config.resource_name("user-pool"),
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            password_policy=cognito.PasswordPolicy(
                min_length=12,
                require_uppercase=True,
                require_digits=True,
                require_symbols=True,
            ),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            removal_policy=config.removal_policy,
        )

        # User pool client
        self.user_pool_client = self.user_pool.add_client(
            "AppClient",
            user_pool_client_name=config.resource_name("app-client"),
            auth_flows=cognito.AuthFlow(
                user_password=True,
                user_srp=True,
            ),
            access_token_validity=cdk.Duration.minutes(config.token_expiry_minutes),
            id_token_validity=cdk.Duration.minutes(config.token_expiry_minutes),
            refresh_token_validity=cdk.Duration.days(7),
            enable_token_revocation=True,
        )

        # Cognito groups (RBAC)
        for group_name in ["BankEmployee", "KnowledgeAdmin", "LoanOfficer", "PlatformAdmin"]:
            cognito.CfnUserPoolGroup(
                self, f"Group{group_name}",
                user_pool_id=self.user_pool.user_pool_id,
                group_name=group_name,
                description=f"{group_name} role for {config.prefix}",
            )

        # Cognito authorizer for API Gateway
        authorizer = apigw.CognitoUserPoolsAuthorizer(
            self, "CognitoAuth",
            cognito_user_pools=[self.user_pool],
            authorizer_name=config.resource_name("cognito-auth"),
        )

        # ══════════════════ QUERY LAMBDA ══════════════════
        base_env = config.lambda_env(
            DOCUMENTS_TABLE=storage.documents_table.table_name,
            CHUNKS_TABLE=storage.chunks_table.table_name,
            PII_VAULT_TABLE=storage.pii_vault_table.table_name,
            QUERY_LOG_TABLE=storage.query_log_table.table_name,
            SESSIONS_TABLE=storage.sessions_table.table_name,
            APP_STATUS_TABLE=storage.app_status_table.table_name,
            FEEDBACK_TABLE=storage.feedback_table.table_name,
            RAW_DOCS_BUCKET=storage.raw_docs_bucket.bucket_name,
            DECISION_DOCS_BUCKET=storage.decision_docs_bucket.bucket_name,
            OPENSEARCH_ENDPOINT=vector.collection.attr_collection_endpoint,
            OPENSEARCH_COLLECTION_NAME=vector.collection_name,
        )

        self.query_fn = lambda_.Function(
            self, "QueryFn",
            function_name=config.resource_name("query-fn"),
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="index.handler",
            code=lambda_.Code.from_asset("lambda/query"),
            timeout=cdk.Duration.seconds(30),
            memory_size=1024,
            environment=base_env,
        )

        # Bedrock permissions (Claude + Titan)
        self.query_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
            resources=[
                f"arn:aws:bedrock:{config.aws_region}::foundation-model/{config.llm_model_id}",
                f"arn:aws:bedrock:{config.aws_region}::foundation-model/{config.embedding_model_id}",
            ],
        ))

        # OpenSearch access
        self.query_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["aoss:APIAccessAll"],
            resources=[vector.collection.attr_arn],
        ))

        # Comprehend for query PII
        self.query_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["comprehend:DetectPiiEntities", "comprehend:DetectEntities"],
            resources=["*"],
        ))

        # DynamoDB access
        for table in [
            storage.documents_table, storage.chunks_table, storage.pii_vault_table,
            storage.query_log_table, storage.sessions_table,
            storage.app_status_table, storage.feedback_table,
        ]:
            table.grant_read_write_data(self.query_fn)

        # KMS access for PII vault decryption
        storage.kms_pii.grant_decrypt(self.query_fn)

        # S3 access for pre-signed URLs
        storage.raw_docs_bucket.grant_read_write(self.query_fn)
        storage.decision_docs_bucket.grant_read(self.query_fn)

        # ══════════════════ API GATEWAY ══════════════════
        self.api = apigw.RestApi(
            self, "BankingRagApi",
            rest_api_name=config.resource_name("api"),
            description=f"{config.prefix} Banking RAG Assistant API",
            deploy_options=apigw.StageOptions(
                stage_name=config.instance_name.lower(),
                tracing_enabled=True,
                metrics_enabled=True,
                logging_level=apigw.MethodLoggingLevel.INFO,
                throttling_rate_limit=100,
                throttling_burst_limit=200,
            ),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=apigw.Cors.ALL_METHODS,
            ),
        )

        # Lambda integration
        query_integration = apigw.LambdaIntegration(self.query_fn)
        auth_opts = apigw.MethodOptions(authorizer=authorizer)

        # Routes
        docs_resource = self.api.root.add_resource("documents")
        docs_resource.add_method("POST", query_integration, **{"method_responses": [], "authorization_type": apigw.AuthorizationType.COGNITO, "authorizer": authorizer})

        query_resource = self.api.root.add_resource("query")
        query_resource.add_method("POST", query_integration, **{"authorization_type": apigw.AuthorizationType.COGNITO, "authorizer": authorizer})

        sessions_resource = self.api.root.add_resource("sessions")
        sessions_resource.add_method("POST", query_integration, **{"authorization_type": apigw.AuthorizationType.COGNITO, "authorizer": authorizer})

        feedback_resource = self.api.root.add_resource("feedback")
        feedback_resource.add_method("POST", query_integration, **{"authorization_type": apigw.AuthorizationType.COGNITO, "authorizer": authorizer})

        apps_resource = self.api.root.add_resource("applications")
        app_id_resource = apps_resource.add_resource("{id}")
        status_resource = app_id_resource.add_resource("status")
        status_resource.add_method("GET", query_integration, **{"authorization_type": apigw.AuthorizationType.COGNITO, "authorizer": authorizer})

        admin_resource = self.api.root.add_resource("admin")
        usage_resource = admin_resource.add_resource("usage")
        usage_resource.add_method("GET", query_integration, **{"authorization_type": apigw.AuthorizationType.COGNITO, "authorizer": authorizer})

        # ══════════════════ OUTPUTS ══════════════════
        cdk.CfnOutput(self, "ApiUrl", value=self.api.url)
        cdk.CfnOutput(self, "UserPoolId", value=self.user_pool.user_pool_id)
        cdk.CfnOutput(self, "UserPoolClientId", value=self.user_pool_client.user_pool_client_id)
