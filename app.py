#!/usr/bin/env python3
"""CDK App entry point for the Banking RAG Assistant.

All resource naming is driven by environment variables:
  COMPANY_CODE  (e.g. TMX)
  INSTANCE_NAME (e.g. DEV, TST, PROD)
  AWS_ACCOUNT   (target account ID)
  AWS_REGION    (target region)

Change ONLY the .env file (or CI/CD env vars) between instances.
No code changes required for DEV → TST → PROD migration.
"""

import os

import aws_cdk as cdk
from dotenv import load_dotenv

from lib.config.app_config import AppConfig
from lib.stacks.storage_stack import StorageStack
from lib.stacks.vector_stack import VectorStack
from lib.stacks.ingestion_stack import IngestionStack
from lib.stacks.api_stack import ApiStack
from lib.stacks.agent_stack import AgentStack
from lib.stacks.observability_stack import ObservabilityStack

# Load .env file if present (local dev); CI/CD sets env vars directly
load_dotenv()

# Build config from environment
config = AppConfig.from_env()

app = cdk.App()

env = cdk.Environment(
    account=config.aws_account,
    region=config.aws_region,
)

# Stack naming: TMX-DEV-Storage, TMX-DEV-Vector, etc.
storage = StorageStack(app, config.stack_name("Storage"), config=config, env=env)
vector = VectorStack(app, config.stack_name("Vector"), config=config, env=env)
ingestion = IngestionStack(
    app, config.stack_name("Ingestion"),
    config=config,
    storage=storage,
    vector=vector,
    env=env,
)
api = ApiStack(
    app, config.stack_name("Api"),
    config=config,
    storage=storage,
    vector=vector,
    env=env,
)
agents = AgentStack(
    app, config.stack_name("Agents"),
    config=config,
    storage=storage,
    vector=vector,
    query_lambda=api.query_fn,
    env=env,
)
observability = ObservabilityStack(
    app, config.stack_name("Observability"),
    config=config,
    api=api,
    env=env,
)

# Tag every resource
for stack in [storage, vector, ingestion, api, agents, observability]:
    cdk.Tags.of(stack).add("Company", config.company_code)
    cdk.Tags.of(stack).add("Instance", config.instance_name)
    cdk.Tags.of(stack).add("Project", "BankingRAG")
    cdk.Tags.of(stack).add("ManagedBy", "aws-cdk")

app.synth()
