"""IngestionStack — EventBridge, SQS, Step Functions, Ingestion Lambdas.

Flow: S3 ObjectCreated → EventBridge → SQS → Step Functions →
      Textract → PII Tokenise → Chunk → Embed → Index

All Lambda function names derived from config.resource_name().
"""

import aws_cdk as cdk
import aws_cdk.aws_events as events
import aws_cdk.aws_events_targets as events_targets
import aws_cdk.aws_iam as iam
import aws_cdk.aws_lambda as lambda_
import aws_cdk.aws_lambda_event_sources as event_sources
import aws_cdk.aws_sqs as sqs
import aws_cdk.aws_sns as sns
import aws_cdk.aws_sns_subscriptions as sns_subs
import aws_cdk.aws_stepfunctions as sfn
import aws_cdk.aws_stepfunctions_tasks as sfn_tasks
from constructs import Construct

from lib.config.app_config import AppConfig
from lib.stacks.storage_stack import StorageStack
from lib.stacks.vector_stack import VectorStack


class IngestionStack(cdk.Stack):

    def __init__(
        self, scope: Construct, stack_id: str, *,
        config: AppConfig,
        storage: StorageStack,
        vector: VectorStack,
        **kwargs,
    ):
        super().__init__(scope, stack_id, **kwargs)

        # ══════════════════ SNS TOPICS ══════════════════
        self.alert_topic = sns.Topic(
            self, "IngestionAlerts",
            topic_name=config.resource_name("ingestion-alerts"),
            display_name=f"{config.prefix} Ingestion Alerts",
        )
        self.alert_topic.add_subscription(
            sns_subs.EmailSubscription(config.admin_email)
        )

        self.success_topic = sns.Topic(
            self, "IngestionSuccess",
            topic_name=config.resource_name("ingestion-success"),
            display_name=f"{config.prefix} Ingestion Complete",
        )

        # ══════════════════ SQS QUEUES ══════════════════
        self.dlq = sqs.Queue(
            self, "IngestionDLQ",
            queue_name=config.resource_name("ingestion-dlq"),
            retention_period=cdk.Duration.days(14),
            removal_policy=config.removal_policy,
        )

        self.ingestion_queue = sqs.Queue(
            self, "IngestionQueue",
            queue_name=config.resource_name("ingestion-jobs"),
            visibility_timeout=cdk.Duration.minutes(15),
            dead_letter_queue=sqs.DeadLetterQueue(
                max_receive_count=3,
                queue=self.dlq,
            ),
            removal_policy=config.removal_policy,
        )

        # ══════════════════ EVENTBRIDGE RULE ══════════════════
        self.upload_rule = events.Rule(
            self, "S3UploadRule",
            rule_name=config.resource_name("s3-upload-rule"),
            event_pattern=events.EventPattern(
                source=["aws.s3"],
                detail_type=["Object Created"],
                detail={
                    "bucket": {"name": [storage.raw_docs_bucket.bucket_name]},
                },
            ),
        )
        self.upload_rule.add_target(
            events_targets.SqsQueue(self.ingestion_queue)
        )

        # ══════════════════ LAMBDA SHARED CONFIG ══════════════════
        lambda_runtime = lambda_.Runtime.PYTHON_3_12
        lambda_timeout = cdk.Duration.minutes(10)
        lambda_memory = 512

        base_env = config.lambda_env(
            DOCUMENTS_TABLE=storage.documents_table.table_name,
            CHUNKS_TABLE=storage.chunks_table.table_name,
            PII_VAULT_TABLE=storage.pii_vault_table.table_name,
            RAW_DOCS_BUCKET=storage.raw_docs_bucket.bucket_name,
            OPENSEARCH_ENDPOINT=vector.collection.attr_collection_endpoint,
            OPENSEARCH_COLLECTION_NAME=vector.collection_name,
            ALERT_TOPIC_ARN=self.alert_topic.topic_arn,
            SUCCESS_TOPIC_ARN=self.success_topic.topic_arn,
        )

        # ══════════════════ LAMBDA FUNCTIONS ══════════════════

        # Textract Lambda
        self.textract_fn = lambda_.Function(
            self, "TextractFn",
            function_name=config.resource_name("textract-fn"),
            runtime=lambda_runtime,
            handler="index.handler",
            code=lambda_.Code.from_asset("lambda/textract"),
            timeout=lambda_timeout,
            memory_size=lambda_memory,
            environment=base_env,
        )

        # PII Tokenisation Lambda
        self.pii_tokenise_fn = lambda_.Function(
            self, "PiiTokeniseFn",
            function_name=config.resource_name("pii-tokenise-fn"),
            runtime=lambda_runtime,
            handler="index.handler",
            code=lambda_.Code.from_asset("lambda/pii_tokenise"),
            timeout=lambda_timeout,
            memory_size=lambda_memory,
            environment=base_env,
        )

        # Chunking Lambda
        self.chunking_fn = lambda_.Function(
            self, "ChunkingFn",
            function_name=config.resource_name("chunking-fn"),
            runtime=lambda_runtime,
            handler="index.handler",
            code=lambda_.Code.from_asset("lambda/chunking"),
            timeout=lambda_timeout,
            memory_size=1024,
            environment=base_env,
        )

        # Embedding Lambda
        self.embedding_fn = lambda_.Function(
            self, "EmbeddingFn",
            function_name=config.resource_name("embedding-fn"),
            runtime=lambda_runtime,
            handler="index.handler",
            code=lambda_.Code.from_asset("lambda/embedding"),
            timeout=lambda_timeout,
            memory_size=lambda_memory,
            # Note: reserved concurrency removed for trial accounts (limit too low)
            # For production: uncomment the line below
            # reserved_concurrent_executions=config.embedding_concurrency,
            environment=base_env,
        )

        # Indexing Lambda
        self.indexing_fn = lambda_.Function(
            self, "IndexingFn",
            function_name=config.resource_name("indexing-fn"),
            runtime=lambda_runtime,
            handler="index.handler",
            code=lambda_.Code.from_asset("lambda/indexing"),
            timeout=lambda_timeout,
            memory_size=lambda_memory,
            environment=base_env,
        )

        # ══════════════════ IAM PERMISSIONS ══════════════════

        # S3 read for textract
        storage.raw_docs_bucket.grant_read(self.textract_fn)

        # Textract permissions
        self.textract_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["textract:StartDocumentTextDetection",
                     "textract:GetDocumentTextDetection",
                     "textract:StartDocumentAnalysis",
                     "textract:GetDocumentAnalysis"],
            resources=["*"],
        ))

        # Comprehend for PII detection
        self.pii_tokenise_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["comprehend:DetectPiiEntities",
                     "comprehend:DetectEntities"],
            resources=["*"],
        ))

        # PII Vault table access
        storage.pii_vault_table.grant_read_write_data(self.pii_tokenise_fn)
        storage.kms_pii.grant_encrypt_decrypt(self.pii_tokenise_fn)

        # Bedrock for embeddings
        self.embedding_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeModel"],
            resources=[f"arn:aws:bedrock:{config.aws_region}::foundation-model/{config.embedding_model_id}"],
        ))

        # OpenSearch for indexing
        self.indexing_fn.add_to_role_policy(iam.PolicyStatement(
            actions=["aoss:APIAccessAll"],
            resources=[vector.collection.attr_arn],
        ))

        # DynamoDB for indexing
        storage.documents_table.grant_read_write_data(self.indexing_fn)
        storage.chunks_table.grant_read_write_data(self.indexing_fn)

        # SNS publish
        self.alert_topic.grant_publish(self.indexing_fn)
        self.success_topic.grant_publish(self.indexing_fn)

        # ══════════════════ STEP FUNCTIONS ══════════════════

        # Step 1: Textract
        step_textract = sfn_tasks.LambdaInvoke(
            self, "StepTextract",
            lambda_function=self.textract_fn,
            output_path="$.Payload",
        )
        step_textract.add_retry(
            errors=["States.ALL"],
            interval=cdk.Duration.seconds(5),
            max_attempts=3,
            backoff_rate=2.0,
        )

        # Step 2: PII Tokenise
        step_pii = sfn_tasks.LambdaInvoke(
            self, "StepPiiTokenise",
            lambda_function=self.pii_tokenise_fn,
            output_path="$.Payload",
        )
        step_pii.add_retry(
            errors=["States.ALL"],
            interval=cdk.Duration.seconds(5),
            max_attempts=3,
            backoff_rate=2.0,
        )

        # Step 3: Chunking
        step_chunk = sfn_tasks.LambdaInvoke(
            self, "StepChunking",
            lambda_function=self.chunking_fn,
            output_path="$.Payload",
        )
        step_chunk.add_retry(
            errors=["States.ALL"],
            interval=cdk.Duration.seconds(5),
            max_attempts=3,
            backoff_rate=2.0,
        )

        # Step 4: Embedding
        step_embed = sfn_tasks.LambdaInvoke(
            self, "StepEmbedding",
            lambda_function=self.embedding_fn,
            output_path="$.Payload",
        )
        step_embed.add_retry(
            errors=["States.ALL"],
            interval=cdk.Duration.seconds(5),
            max_attempts=3,
            backoff_rate=2.0,
        )

        # Step 5: Indexing
        step_index = sfn_tasks.LambdaInvoke(
            self, "StepIndexing",
            lambda_function=self.indexing_fn,
            output_path="$.Payload",
        )
        step_index.add_retry(
            errors=["States.ALL"],
            interval=cdk.Duration.seconds(5),
            max_attempts=3,
            backoff_rate=2.0,
        )

        # Failure state: alert admin
        fail_state = sfn.Fail(self, "IngestionFailed", cause="Ingestion failed after 3 retries")

        # Chain steps
        definition = (
            step_textract
            .next(step_pii)
            .next(step_chunk)
            .next(step_embed)
            .next(step_index)
        )

        self.state_machine = sfn.StateMachine(
            self, "IngestionStateMachine",
            state_machine_name=config.resource_name("ingestion-sm"),
            definition_body=sfn.DefinitionBody.from_chainable(definition),
            timeout=cdk.Duration.minutes(60),
            tracing_enabled=True,
            removal_policy=config.removal_policy,
        )

        # ══════════════════ SQS → STEP FUNCTIONS TRIGGER ══════════════════
        # Lambda that reads from SQS and starts Step Functions execution
        self.trigger_fn = lambda_.Function(
            self, "TriggerFn",
            function_name=config.resource_name("ingestion-trigger-fn"),
            runtime=lambda_runtime,
            handler="index.handler",
            code=lambda_.Code.from_asset("lambda/ingestion_trigger"),
            timeout=cdk.Duration.seconds(30),
            memory_size=256,
            environment={
                **base_env,
                "STATE_MACHINE_ARN": self.state_machine.state_machine_arn,
            },
        )
        self.state_machine.grant_start_execution(self.trigger_fn)

        self.trigger_fn.add_event_source(
            event_sources.SqsEventSource(
                self.ingestion_queue,
                batch_size=config.ingestion_batch_size,
            )
        )

        # ══════════════════ OUTPUTS ══════════════════
        cdk.CfnOutput(self, "StateMachineArn", value=self.state_machine.state_machine_arn)
        cdk.CfnOutput(self, "IngestionQueueUrl", value=self.ingestion_queue.queue_url)
        cdk.CfnOutput(self, "DLQUrl", value=self.dlq.queue_url)
