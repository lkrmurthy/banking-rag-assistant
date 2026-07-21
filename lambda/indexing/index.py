"""Indexing Lambda — writes vectors to OpenSearch and metadata to DynamoDB.

Input (from Step Functions):
  { "bucket", "key", "doc_id", "chunks": [{"chunk_id","text","embedding",...}] }

Output:
  { "doc_id", "indexed_count", "status": "INDEXED" }

Also publishes success notification to SNS.
"""

import json
import os
from datetime import datetime, timezone

import boto3
from opensearchpy import OpenSearch, RequestsHttpConnection
from requests_aws4auth import AWS4Auth

dynamodb = boto3.resource("dynamodb")
sns_client = boto3.client("sns")

DOCUMENTS_TABLE = os.environ.get("DOCUMENTS_TABLE", "")
CHUNKS_TABLE = os.environ.get("CHUNKS_TABLE", "")
OPENSEARCH_ENDPOINT = os.environ.get("OPENSEARCH_ENDPOINT", "")
OPENSEARCH_COLLECTION_NAME = os.environ.get("OPENSEARCH_COLLECTION_NAME", "")
SUCCESS_TOPIC_ARN = os.environ.get("SUCCESS_TOPIC_ARN", "")
RESOURCE_PREFIX = os.environ.get("RESOURCE_PREFIX", "tmx-dev")
AWS_REGION = os.environ.get("AWS_REGION_NAME", "us-east-1")

INDEX_NAME = "knowledge-base-index"


def handler(event, context):
    """Index embedded chunks into OpenSearch and write metadata to DynamoDB."""
    doc_id = event["doc_id"]
    bucket = event["bucket"]
    key = event["key"]
    chunks = event.get("chunks", [])

    print(f"[{RESOURCE_PREFIX}] Indexing {len(chunks)} chunks for doc_id={doc_id}")

    now = datetime.now(timezone.utc).isoformat()

    # Write document metadata to DynamoDB
    docs_table = dynamodb.Table(DOCUMENTS_TABLE)
    docs_table.put_item(Item={
        "doc_id": doc_id,
        "s3_bucket": bucket,
        "s3_key": key,
        "status": "INDEXED",
        "chunk_count": len(chunks),
        "uploaded_at": now,
        "indexed_at": now,
        "version": "1",
    })

    # Write chunks to DynamoDB
    chunks_table = dynamodb.Table(CHUNKS_TABLE)
    indexed_count = 0

    with chunks_table.batch_writer() as batch:
        for chunk in chunks:
            if not chunk.get("embedding"):
                continue

            batch.put_item(Item={
                "chunk_id": chunk["chunk_id"],
                "doc_id": doc_id,
                "text": chunk["text"],
                "chunk_type": chunk.get("chunk_type", "prose"),
                "token_count": chunk.get("token_count", 0),
                "indexed_at": now,
            })
            indexed_count += 1

    # Index vectors into OpenSearch
    if OPENSEARCH_ENDPOINT and indexed_count > 0:
        try:
            os_client = _get_opensearch_client()
            _ensure_index(os_client)

            for chunk in chunks:
                if not chunk.get("embedding"):
                    continue

                os_client.index(
                    index=INDEX_NAME,
                    id=chunk["chunk_id"],
                    body={
                        "chunk_id": chunk["chunk_id"],
                        "doc_id": doc_id,
                        "text": chunk["text"],
                        "chunk_type": chunk.get("chunk_type", "prose"),
                        "vector": chunk["embedding"],
                        "indexed_at": now,
                    },
                )

            print(f"Indexed {indexed_count} chunks in OpenSearch")
        except Exception as e:
            print(f"OpenSearch indexing error (non-fatal for POC): {e}")

    # Notify success
    if SUCCESS_TOPIC_ARN:
        sns_client.publish(
            TopicArn=SUCCESS_TOPIC_ARN,
            Subject=f"[{RESOURCE_PREFIX}] Ingestion complete: {doc_id}",
            Message=f"Document {key} indexed successfully.\n"
                    f"Chunks: {indexed_count}\nDoc ID: {doc_id}",
        )

    return {
        "doc_id": doc_id,
        "indexed_count": indexed_count,
        "status": "INDEXED",
    }


def _get_opensearch_client():
    """Create authenticated OpenSearch client."""
    credentials = boto3.Session().get_credentials()
    auth = AWS4Auth(
        credentials.access_key,
        credentials.secret_key,
        AWS_REGION,
        "aoss",
        session_token=credentials.token,
    )

    endpoint = OPENSEARCH_ENDPOINT.replace("https://", "")

    return OpenSearch(
        hosts=[{"host": endpoint, "port": 443}],
        http_auth=auth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection,
    )


def _ensure_index(client):
    """Create the vector index if it doesn't exist."""
    if not client.indices.exists(index=INDEX_NAME):
        client.indices.create(
            index=INDEX_NAME,
            body={
                "settings": {
                    "index": {"knn": True, "knn.algo_param.ef_search": 512}
                },
                "mappings": {
                    "properties": {
                        "vector": {
                            "type": "knn_vector",
                            "dimension": 1024,
                            "method": {
                                "engine": "faiss",
                                "name": "hnsw",
                                "space_type": "cosinesimil",
                            },
                        },
                        "text": {"type": "text"},
                        "chunk_id": {"type": "keyword"},
                        "doc_id": {"type": "keyword"},
                        "chunk_type": {"type": "keyword"},
                        "indexed_at": {"type": "date"},
                    }
                },
            },
        )
        print(f"Created index: {INDEX_NAME}")
