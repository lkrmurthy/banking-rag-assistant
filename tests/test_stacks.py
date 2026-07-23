"""CDK unit tests — verify all stacks synthesize without errors."""

import os
import pytest
import aws_cdk as cdk
from aws_cdk.assertions import Template

# Set test environment variables before importing stacks
os.environ["COMPANY_CODE"] = "TMX"
os.environ["INSTANCE_NAME"] = "DEV"
os.environ["AWS_ACCOUNT"] = "123456789012"
os.environ["AWS_REGION"] = "us-east-1"
os.environ["ADMIN_EMAIL"] = "test@example.com"

from lib.config.app_config import AppConfig
from lib.stacks.storage_stack import StorageStack
from lib.stacks.vector_stack import VectorStack
from lib.stacks.ingestion_stack import IngestionStack
from lib.stacks.api_stack import ApiStack
from lib.stacks.agent_stack import AgentStack
from lib.stacks.observability_stack import ObservabilityStack


@pytest.fixture
def config():
    return AppConfig.from_env()


@pytest.fixture
def app():
    return cdk.App()


class TestConfig:
    def test_resource_name(self, config):
        assert config.resource_name("raw-docs") == "tmx-dev-raw-docs"

    def test_stack_name(self, config):
        assert config.stack_name("Storage") == "TMX-DEV-Storage"

    def test_prefix(self, config):
        assert config.prefix == "tmx-dev"

    def test_not_production(self, config):
        assert config.is_production is False


class TestStorageStack:
    def test_synthesizes(self, app, config):
        stack = StorageStack(app, "TestStorage", config=config,
                            env=cdk.Environment(account="123456789012", region="us-east-1"))
        template = Template.from_stack(stack)

        # Verify KMS keys created
        template.resource_count_is("AWS::KMS::Key", 3)

        # Verify S3 buckets created
        template.resource_count_is("AWS::S3::Bucket", 3)

        # Verify DynamoDB tables created
        template.resource_count_is("AWS::DynamoDB::Table", 8)


class TestVectorStack:
    def test_synthesizes(self, app, config):
        stack = VectorStack(app, "TestVector", config=config,
                           env=cdk.Environment(account="123456789012", region="us-east-1"))
        template = Template.from_stack(stack)

        # Verify OpenSearch collection
        template.resource_count_is("AWS::OpenSearchServerless::Collection", 1)

        # Verify policies
        template.resource_count_is("AWS::OpenSearchServerless::SecurityPolicy", 2)
        template.resource_count_is("AWS::OpenSearchServerless::AccessPolicy", 1)


class TestIngestionStack:
    def test_synthesizes(self, app, config):
        storage = StorageStack(app, "TestStorage2", config=config,
                              env=cdk.Environment(account="123456789012", region="us-east-1"))
        vector = VectorStack(app, "TestVector2", config=config,
                            env=cdk.Environment(account="123456789012", region="us-east-1"))
        stack = IngestionStack(app, "TestIngestion", config=config,
                              storage=storage, vector=vector,
                              env=cdk.Environment(account="123456789012", region="us-east-1"))
        template = Template.from_stack(stack)

        # Verify Lambda functions (6: textract, pii, chunking, embedding, indexing, trigger)
        template.resource_count_is("AWS::Lambda::Function", 6)

        # Verify Step Functions state machine
        template.resource_count_is("AWS::StepFunctions::StateMachine", 1)

        # Verify SQS queues (ingestion + DLQ)
        template.resource_count_is("AWS::SQS::Queue", 2)


class TestApiStack:
    def test_synthesizes(self, app, config):
        storage = StorageStack(app, "TestStorage3", config=config,
                              env=cdk.Environment(account="123456789012", region="us-east-1"))
        vector = VectorStack(app, "TestVector3", config=config,
                            env=cdk.Environment(account="123456789012", region="us-east-1"))
        stack = ApiStack(app, "TestApi", config=config,
                        storage=storage, vector=vector,
                        env=cdk.Environment(account="123456789012", region="us-east-1"))
        template = Template.from_stack(stack)

        # Verify Cognito User Pool
        template.resource_count_is("AWS::Cognito::UserPool", 1)

        # Verify API Gateway
        template.resource_count_is("AWS::ApiGateway::RestApi", 1)

        # Verify Query Lambda
        template.resource_count_is("AWS::Lambda::Function", 1)


class TestObservabilityStack:
    def test_synthesizes(self, app, config):
        storage = StorageStack(app, "TestStorage4", config=config,
                              env=cdk.Environment(account="123456789012", region="us-east-1"))
        vector = VectorStack(app, "TestVector4", config=config,
                            env=cdk.Environment(account="123456789012", region="us-east-1"))
        api = ApiStack(app, "TestApi2", config=config,
                      storage=storage, vector=vector,
                      env=cdk.Environment(account="123456789012", region="us-east-1"))
        stack = ObservabilityStack(app, "TestObs", config=config, api=api,
                                  env=cdk.Environment(account="123456789012", region="us-east-1"))
        template = Template.from_stack(stack)

        # Verify CloudWatch alarms (6: latency, errors, grounding, override, pii, vault)
        template.resource_count_is("AWS::CloudWatch::Alarm", 6)

        # Verify Dashboard
        template.resource_count_is("AWS::CloudWatch::Dashboard", 1)


class TestAgentStack:
    def test_synthesizes(self, app, config):
        storage = StorageStack(app, "TestStorage5", config=config,
                              env=cdk.Environment(account="123456789012", region="us-east-1"))
        vector = VectorStack(app, "TestVector5", config=config,
                            env=cdk.Environment(account="123456789012", region="us-east-1"))
        api = ApiStack(app, "TestApi3", config=config,
                      storage=storage, vector=vector,
                      env=cdk.Environment(account="123456789012", region="us-east-1"))
        stack = AgentStack(app, "TestAgents", config=config,
                          storage=storage, vector=vector,
                          query_lambda=api.query_fn,
                          env=cdk.Environment(account="123456789012", region="us-east-1"))
        template = Template.from_stack(stack)

        # Verify 4 Bedrock Agents (Supervisor + 3 specialists)
        template.resource_count_is("AWS::Bedrock::Agent", 4)

        # Verify 4 Agent Aliases (one per agent)
        template.resource_count_is("AWS::Bedrock::AgentAlias", 4)

        # Verify IAM roles (4 agent roles)
        template.resource_count_is("AWS::IAM::Role", 4)
