"""Embedding Lambda — generates vector embeddings for each chunk.

Input (from Step Functions):
  { ..., "chunks": [{"chunk_id", "text", ...}] }

Output:
  { ..., "chunks": [{"chunk_id", "text", "embedding": [...], ...}] }

Calls Bedrock Titan Embeddings V2 (1024 dimensions).
Processes chunks in batch within a single invocation.
"""

import json
import os

import boto3

bedrock = boto3.client("bedrock-runtime")

EMBEDDING_MODEL_ID = os.environ.get("EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0")
RESOURCE_PREFIX = os.environ.get("RESOURCE_PREFIX", "tmx-dev")


def handler(event, context):
    """Generate embeddings for all chunks in the event."""
    chunks = event.get("chunks", [])
    print(f"[{RESOURCE_PREFIX}] Embedding {len(chunks)} chunks with {EMBEDDING_MODEL_ID}")

    embedded_chunks = []

    for chunk in chunks:
        text = chunk["text"]

        # Skip empty chunks
        if not text.strip():
            continue

        # Truncate to model's max input (8192 tokens ~ 32000 chars)
        if len(text) > 30000:
            text = text[:30000]

        try:
            response = bedrock.invoke_model(
                modelId=EMBEDDING_MODEL_ID,
                contentType="application/json",
                accept="application/json",
                body=json.dumps({
                    "inputText": text,
                    "dimensions": 1024,
                    "normalize": True,
                }),
            )

            response_body = json.loads(response["body"].read())
            embedding = response_body.get("embedding", [])

            embedded_chunks.append({
                **chunk,
                "embedding": embedding,
                "embedding_dim": len(embedding),
            })

        except Exception as e:
            print(f"Error embedding chunk {chunk['chunk_id']}: {e}")
            # Still include the chunk without embedding — indexing can handle it
            embedded_chunks.append({
                **chunk,
                "embedding": [],
                "embedding_error": str(e),
            })

    print(f"Successfully embedded {len([c for c in embedded_chunks if c.get('embedding')])} / {len(chunks)} chunks")

    return {
        **event,
        "chunks": embedded_chunks,
    }
