"""Ingestion Trigger Lambda — reads from SQS and starts Step Functions execution.

Input: SQS event containing S3 ObjectCreated details from EventBridge.
Output: Starts the ingestion state machine with the S3 object info.
"""

import json
import os
import uuid

import boto3

sfn_client = boto3.client("stepfunctions")
STATE_MACHINE_ARN = os.environ["STATE_MACHINE_ARN"]


def handler(event, context):
    """Process each SQS record and start a Step Functions execution."""
    for record in event.get("Records", []):
        body = json.loads(record["body"])

        # EventBridge wraps S3 event in 'detail'
        detail = body.get("detail", body)
        bucket = detail.get("bucket", {}).get("name", "")
        key = detail.get("object", {}).get("key", "")

        if not bucket or not key:
            print(f"Skipping record — missing bucket/key: {body}")
            continue

        execution_input = json.dumps({
            "bucket": bucket,
            "key": key,
            "doc_id": f"doc-{uuid.uuid4().hex[:12]}",
            "source_event": detail,
        })

        execution_name = f"ingest-{uuid.uuid4().hex[:16]}"

        print(f"Starting execution: {execution_name} for s3://{bucket}/{key}")

        sfn_client.start_execution(
            stateMachineArn=STATE_MACHINE_ARN,
            name=execution_name,
            input=execution_input,
        )

    return {"statusCode": 200, "started": len(event.get("Records", []))}
