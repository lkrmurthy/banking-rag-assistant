"""VectorStack — OpenSearch Serverless collection for vector + keyword hybrid search.

Resources created:
  - OpenSearch Serverless encryption policy
  - OpenSearch Serverless network policy (VPC or public for POC)
  - OpenSearch Serverless data access policy
  - OpenSearch Serverless collection (VECTORSEARCH type)
"""

import json

import aws_cdk as cdk
import aws_cdk.aws_opensearchserverless as oss
from constructs import Construct

from lib.config.app_config import AppConfig


class VectorStack(cdk.Stack):

    def __init__(self, scope: Construct, stack_id: str, *, config: AppConfig, **kwargs):
        super().__init__(scope, stack_id, **kwargs)
        self.config = config

        # Collection name must be <= 32 chars, lowercase, no underscores
        self.collection_name = config.resource_name("vectors")[:32].replace("_", "-")

        account = cdk.Stack.of(self).account

        # ══════════════════ ENCRYPTION POLICY ══════════════════
        self.encryption_policy = oss.CfnSecurityPolicy(
            self, "EncPolicy",
            name=f"{self.collection_name}-enc",
            type="encryption",
            policy=json.dumps({
                "Rules": [{
                    "ResourceType": "collection",
                    "Resource": [f"collection/{self.collection_name}"],
                }],
                "AWSOwnedKey": True,
            }),
        )

        # ══════════════════ NETWORK POLICY ══════════════════
        # For POC: public access. For PROD: restrict to VPC endpoint.
        self.network_policy = oss.CfnSecurityPolicy(
            self, "NetPolicy",
            name=f"{self.collection_name}-net",
            type="network",
            policy=json.dumps([{
                "Rules": [
                    {"ResourceType": "collection", "Resource": [f"collection/{self.collection_name}"]},
                    {"ResourceType": "dashboard", "Resource": [f"collection/{self.collection_name}"]},
                ],
                "AllowFromPublic": True,
            }]),
        )

        # ══════════════════ DATA ACCESS POLICY ══════════════════
        self.data_access_policy = oss.CfnAccessPolicy(
            self, "DataPolicy",
            name=f"{self.collection_name}-dap",
            type="data",
            policy=json.dumps([{
                "Rules": [
                    {
                        "ResourceType": "index",
                        "Resource": [f"index/{self.collection_name}/*"],
                        "Permission": [
                            "aoss:CreateIndex", "aoss:DeleteIndex", "aoss:UpdateIndex",
                            "aoss:DescribeIndex", "aoss:ReadDocument", "aoss:WriteDocument",
                        ],
                    },
                    {
                        "ResourceType": "collection",
                        "Resource": [f"collection/{self.collection_name}"],
                        "Permission": [
                            "aoss:CreateCollectionItems", "aoss:DeleteCollectionItems",
                            "aoss:UpdateCollectionItems", "aoss:DescribeCollectionItems",
                        ],
                    },
                ],
                "Principal": [f"arn:aws:iam::{account}:root"],
            }]),
        )

        # ══════════════════ COLLECTION ══════════════════
        self.collection = oss.CfnCollection(
            self, "VectorCollection",
            name=self.collection_name,
            type="VECTORSEARCH",
            description=f"Vector store for {config.prefix} Banking RAG",
        )
        self.collection.apply_removal_policy(config.removal_policy)
        self.collection.add_dependency(self.encryption_policy)
        self.collection.add_dependency(self.network_policy)
        self.collection.add_dependency(self.data_access_policy)

        # ══════════════════ OUTPUTS ══════════════════
        cdk.CfnOutput(self, "CollectionEndpoint",
                       value=self.collection.attr_collection_endpoint)
        cdk.CfnOutput(self, "CollectionArn",
                       value=self.collection.attr_arn)
        cdk.CfnOutput(self, "CollectionName",
                       value=self.collection_name)
