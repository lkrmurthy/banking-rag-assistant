"""AgentStack — Bedrock Multi-Agent (Supervisor + 3 Specialist Agents).

Architecture:
  Supervisor Agent (routes queries by domain)
    ├── Compliance Agent  → searches compliance/regulatory documents
    ├── Product Agent     → searches product guides, rate sheets
    └── Operations Agent  → searches operational procedures

Each specialist agent has:
  - Its own Knowledge Base association (filtered by document domain)
  - An action group wired to the Query Lambda for tool use
  - Parallel execution with 3-second timeout per agent

The Supervisor Agent:
  - Classifies the query domain (compliance / product / operations / multi)
  - Routes to 1 or more specialists in parallel
  - Synthesises results from multiple agents into one coherent answer
"""

import json

import aws_cdk as cdk
import aws_cdk.aws_bedrock as bedrock
import aws_cdk.aws_iam as iam
import aws_cdk.aws_lambda as lambda_
from constructs import Construct

from lib.config.app_config import AppConfig
from lib.stacks.storage_stack import StorageStack
from lib.stacks.vector_stack import VectorStack


# Agent instructions
SUPERVISOR_INSTRUCTION = """You are a routing supervisor for a banking knowledge assistant.
Your job is to classify the user's question into one or more domains and route to specialists.

Domains:
- COMPLIANCE: regulatory questions, Basel III, GDPR, AML, KYC, audit procedures
- PRODUCT: product features, rates, mortgage policy, credit cards, loans, accounts
- OPERATIONS: step-by-step procedures, complaint handling, onboarding, internal processes

Rules:
1. If the question spans multiple domains, route to ALL relevant specialists.
2. After receiving specialist responses, synthesise them into one coherent answer.
3. If specialists return conflicting information, flag it clearly to the user.
4. Always include source citations from the specialists.
5. Never fabricate information — only use what the specialists return."""

COMPLIANCE_INSTRUCTION = """You are a compliance specialist for a banking knowledge assistant.
You answer questions about regulatory requirements, Basel III, GDPR, AML/KYC procedures,
audit requirements, and compliance policies.
Only answer from the provided knowledge base context. If you don't have the information, say so.
Always cite the source document and section."""

PRODUCT_INSTRUCTION = """You are a product specialist for a banking knowledge assistant.
You answer questions about banking products: mortgages, loans, credit cards, savings accounts,
interest rates, product eligibility, and pricing.
Only answer from the provided knowledge base context. If you don't have the information, say so.
Always cite the source document and section."""

OPERATIONS_INSTRUCTION = """You are an operations specialist for a banking knowledge assistant.
You answer questions about internal procedures: customer onboarding, complaint handling,
account management, operational workflows, and step-by-step process guides.
Only answer from the provided knowledge base context. If you don't have the information, say so.
Always cite the source document and section."""


class AgentStack(cdk.Stack):

    def __init__(
        self, scope: Construct, stack_id: str, *,
        config: AppConfig,
        storage: StorageStack,
        vector: VectorStack,
        query_lambda: lambda_.IFunction,
        **kwargs,
    ):
        super().__init__(scope, stack_id, **kwargs)

        region = cdk.Stack.of(self).region
        account = cdk.Stack.of(self).account
        foundation_model = config.llm_model_id

        # ══════════════════ SPECIALIST AGENT ROLES ══════════════════

        def create_agent_role(agent_name: str) -> iam.Role:
            """Create IAM role for a Bedrock Agent."""
            role = iam.Role(
                self, f"{agent_name}Role",
                assumed_by=iam.ServicePrincipal("bedrock.amazonaws.com"),
                description=f"Role for {config.prefix} {agent_name} Bedrock Agent",
            )
            # Allow invoking the foundation model
            role.add_to_policy(iam.PolicyStatement(
                actions=["bedrock:InvokeModel"],
                resources=[f"arn:aws:bedrock:{region}::foundation-model/{foundation_model}"],
            ))
            # Allow OpenSearch access for retrieval
            role.add_to_policy(iam.PolicyStatement(
                actions=["aoss:APIAccessAll"],
                resources=[vector.collection.attr_arn],
            ))
            return role

        # ══════════════════ ACTION GROUP SCHEMA ══════════════════
        # Each specialist can call the query Lambda as a tool to search the knowledge base

        search_schema = json.dumps({
            "openapi": "3.0.0",
            "info": {"title": "Knowledge Base Search", "version": "1.0.0"},
            "paths": {
                "/search": {
                    "post": {
                        "summary": "Search the knowledge base for relevant documents",
                        "operationId": "searchKnowledgeBase",
                        "requestBody": {
                            "required": True,
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "query": {
                                                "type": "string",
                                                "description": "The search query to find relevant documents",
                                            },
                                            "domain_filter": {
                                                "type": "string",
                                                "enum": ["compliance", "product", "operations"],
                                                "description": "Filter results by document domain",
                                            },
                                            "max_results": {
                                                "type": "integer",
                                                "description": "Maximum number of results to return",
                                                "default": 5,
                                            },
                                        },
                                        "required": ["query"],
                                    }
                                }
                            },
                        },
                        "responses": {
                            "200": {
                                "description": "Search results with relevant document chunks",
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "object",
                                            "properties": {
                                                "results": {
                                                    "type": "array",
                                                    "items": {
                                                        "type": "object",
                                                        "properties": {
                                                            "text": {"type": "string"},
                                                            "doc_id": {"type": "string"},
                                                            "score": {"type": "number"},
                                                        },
                                                    },
                                                }
                                            },
                                        }
                                    }
                                },
                            }
                        },
                    }
                }
            },
        })

        # ══════════════════ COMPLIANCE AGENT ══════════════════

        compliance_role = create_agent_role("ComplianceAgent")

        self.compliance_agent = bedrock.CfnAgent(
            self, "ComplianceAgent",
            agent_name=config.resource_name("compliance-agent"),
            description="Specialist agent for compliance and regulatory questions",
            foundation_model=foundation_model,
            instruction=COMPLIANCE_INSTRUCTION,
            agent_resource_role_arn=compliance_role.role_arn,
            idle_session_ttl_in_seconds=900,
            auto_prepare=True,
            action_groups=[
                bedrock.CfnAgent.AgentActionGroupProperty(
                    action_group_name="search-compliance-kb",
                    description="Search the compliance knowledge base",
                    action_group_executor=bedrock.CfnAgent.ActionGroupExecutorProperty(
                        lambda_=query_lambda.function_arn,
                    ),
                    api_schema=bedrock.CfnAgent.APISchemaProperty(
                        payload=search_schema,
                    ),
                ),
            ],
        )
        self.compliance_agent.apply_removal_policy(config.removal_policy)

        self.compliance_alias = bedrock.CfnAgentAlias(
            self, "ComplianceAlias",
            agent_id=self.compliance_agent.attr_agent_id,
            agent_alias_name="live",
        )
        self.compliance_alias.add_dependency(self.compliance_agent)

        # ══════════════════ PRODUCT AGENT ══════════════════

        product_role = create_agent_role("ProductAgent")

        self.product_agent = bedrock.CfnAgent(
            self, "ProductAgent",
            agent_name=config.resource_name("product-agent"),
            description="Specialist agent for banking product questions",
            foundation_model=foundation_model,
            instruction=PRODUCT_INSTRUCTION,
            agent_resource_role_arn=product_role.role_arn,
            idle_session_ttl_in_seconds=900,
            auto_prepare=True,
            action_groups=[
                bedrock.CfnAgent.AgentActionGroupProperty(
                    action_group_name="search-product-kb",
                    description="Search the product knowledge base",
                    action_group_executor=bedrock.CfnAgent.ActionGroupExecutorProperty(
                        lambda_=query_lambda.function_arn,
                    ),
                    api_schema=bedrock.CfnAgent.APISchemaProperty(
                        payload=search_schema,
                    ),
                ),
            ],
        )
        self.product_agent.apply_removal_policy(config.removal_policy)

        self.product_alias = bedrock.CfnAgentAlias(
            self, "ProductAlias",
            agent_id=self.product_agent.attr_agent_id,
            agent_alias_name="live",
        )
        self.product_alias.add_dependency(self.product_agent)

        # ══════════════════ OPERATIONS AGENT ══════════════════

        operations_role = create_agent_role("OperationsAgent")

        self.operations_agent = bedrock.CfnAgent(
            self, "OperationsAgent",
            agent_name=config.resource_name("operations-agent"),
            description="Specialist agent for operational procedure questions",
            foundation_model=foundation_model,
            instruction=OPERATIONS_INSTRUCTION,
            agent_resource_role_arn=operations_role.role_arn,
            idle_session_ttl_in_seconds=900,
            auto_prepare=True,
            action_groups=[
                bedrock.CfnAgent.AgentActionGroupProperty(
                    action_group_name="search-operations-kb",
                    description="Search the operations knowledge base",
                    action_group_executor=bedrock.CfnAgent.ActionGroupExecutorProperty(
                        lambda_=query_lambda.function_arn,
                    ),
                    api_schema=bedrock.CfnAgent.APISchemaProperty(
                        payload=search_schema,
                    ),
                ),
            ],
        )
        self.operations_agent.apply_removal_policy(config.removal_policy)

        self.operations_alias = bedrock.CfnAgentAlias(
            self, "OperationsAlias",
            agent_id=self.operations_agent.attr_agent_id,
            agent_alias_name="live",
        )
        self.operations_alias.add_dependency(self.operations_agent)

        # ══════════════════ SUPERVISOR AGENT ══════════════════

        supervisor_role = create_agent_role("SupervisorAgent")

        # Supervisor can invoke the specialist agents
        supervisor_role.add_to_policy(iam.PolicyStatement(
            actions=["bedrock:InvokeAgent"],
            resources=[
                self.compliance_agent.attr_agent_arn,
                self.product_agent.attr_agent_arn,
                self.operations_agent.attr_agent_arn,
            ],
        ))

        self.supervisor_agent = bedrock.CfnAgent(
            self, "SupervisorAgent",
            agent_name=config.resource_name("supervisor-agent"),
            description="Supervisor agent that routes queries to domain specialists",
            foundation_model=foundation_model,
            instruction=SUPERVISOR_INSTRUCTION,
            agent_resource_role_arn=supervisor_role.role_arn,
            idle_session_ttl_in_seconds=1800,
            auto_prepare=True,
        )
        self.supervisor_agent.apply_removal_policy(config.removal_policy)

        self.supervisor_alias = bedrock.CfnAgentAlias(
            self, "SupervisorAlias",
            agent_id=self.supervisor_agent.attr_agent_id,
            agent_alias_name="live",
        )
        self.supervisor_alias.add_dependency(self.supervisor_agent)

        # ══════════════════ LAMBDA PERMISSIONS ══════════════════
        # Grant agents permission to invoke the query Lambda
        # Using CfnPermission directly to avoid circular dependency

        for agent_ref, name in [
            (self.compliance_agent, "Compliance"),
            (self.product_agent, "Product"),
            (self.operations_agent, "Operations"),
        ]:
            lambda_.CfnPermission(
                self, f"Allow{name}AgentInvoke",
                action="lambda:InvokeFunction",
                function_name=query_lambda.function_name,
                principal="bedrock.amazonaws.com",
                source_arn=agent_ref.attr_agent_arn,
            )

        # ══════════════════ OUTPUTS ══════════════════
        cdk.CfnOutput(self, "SupervisorAgentId",
                       value=self.supervisor_agent.attr_agent_id)
        cdk.CfnOutput(self, "SupervisorAliasId",
                       value=self.supervisor_alias.attr_agent_alias_id)
        cdk.CfnOutput(self, "ComplianceAgentId",
                       value=self.compliance_agent.attr_agent_id)
        cdk.CfnOutput(self, "ProductAgentId",
                       value=self.product_agent.attr_agent_id)
        cdk.CfnOutput(self, "OperationsAgentId",
                       value=self.operations_agent.attr_agent_id)
