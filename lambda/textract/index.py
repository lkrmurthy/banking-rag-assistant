"""Textract Lambda — starts async text extraction from S3 document.

Input (from Step Functions):
  { "bucket": "...", "key": "...", "doc_id": "..." }

Output:
  { ...input, "extracted_text": "...", "tables": [...] }

Uses async Textract API for large documents.
For POC simplicity, uses synchronous detect_document_text for small files
and async start_document_analysis for larger ones.
"""

import json
import os
import time

import boto3

s3_client = boto3.client("s3")
textract_client = boto3.client("textract")

RESOURCE_PREFIX = os.environ.get("RESOURCE_PREFIX", "tmx-dev")


def handler(event, context):
    """Extract text from the uploaded document using Textract."""
    bucket = event["bucket"]
    key = event["key"]
    doc_id = event["doc_id"]

    print(f"[{RESOURCE_PREFIX}] Textract processing: s3://{bucket}/{key} (doc_id={doc_id})")

    # Get file size to decide sync vs async
    head = s3_client.head_object(Bucket=bucket, Key=key)
    file_size_mb = head["ContentLength"] / (1024 * 1024)

    if file_size_mb < 5:
        # Synchronous for small files (< 5 MB)
        result = textract_client.detect_document_text(
            Document={"S3Object": {"Bucket": bucket, "Name": key}}
        )
        text_blocks = [
            block["Text"]
            for block in result.get("Blocks", [])
            if block["BlockType"] == "LINE"
        ]
        extracted_text = "\n".join(text_blocks)
        tables = []
    else:
        # Async for larger files
        response = textract_client.start_document_analysis(
            DocumentLocation={"S3Object": {"Bucket": bucket, "Name": key}},
            FeatureTypes=["TABLES", "FORMS"],
        )
        job_id = response["JobId"]
        print(f"Started async Textract job: {job_id}")

        # Poll for completion (Step Functions retry handles timeouts)
        extracted_text, tables = _wait_for_job(job_id)

    print(f"Extracted {len(extracted_text)} chars, {len(tables)} tables")

    return {
        **event,
        "extracted_text": extracted_text,
        "tables": tables,
        "text_length": len(extracted_text),
    }


def _wait_for_job(job_id, max_wait=300):
    """Poll Textract async job until completion."""
    waited = 0
    while waited < max_wait:
        result = textract_client.get_document_analysis(JobId=job_id)
        status = result["JobStatus"]

        if status == "SUCCEEDED":
            lines = []
            tables = []
            for block in result.get("Blocks", []):
                if block["BlockType"] == "LINE":
                    lines.append(block["Text"])
                elif block["BlockType"] == "TABLE":
                    tables.append(block.get("Id", ""))
            return "\n".join(lines), tables

        elif status == "FAILED":
            raise RuntimeError(f"Textract job {job_id} failed: {result.get('StatusMessage')}")

        time.sleep(5)
        waited += 5

    raise TimeoutError(f"Textract job {job_id} timed out after {max_wait}s")
