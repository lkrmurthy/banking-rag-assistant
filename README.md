# Banking RAG Assistant — Enterprise Knowledge Platform

AWS Generative AI platform for banking & financial services. Uses RAG (Retrieval-Augmented Generation) with multi-agent agentic AI, PII tokenisation vault, and human-in-the-loop decision review.

## Quick Start

```bash
# 1. Clone the repo
git clone https://github.com/lkrmurthy/banking-rag-assistant.git
cd banking-rag-assistant

# 2. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate  # macOS/Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your environment
copy .env.example .env
# Edit .env with your AWS account, region, and email

# 5. Bootstrap CDK (first time only)
cdk bootstrap

# 6. Deploy all stacks
cdk deploy --all --require-approval never

# 7. Destroy when done (avoids charges)
cdk destroy --all --force
```

## Configuration

**All resource names are driven by environment variables.** Change ONLY the `.env` file between instances:

| Variable | Example | Description |
|---|---|---|
| `COMPANY_CODE` | TMX | 3-letter company code (in all resource names) |
| `INSTANCE_NAME` | DEV | Instance: DEV, TST, PROD |
| `AWS_ACCOUNT` | 022267197792 | Target AWS account ID |
| `AWS_REGION` | us-east-1 | Target region |
| `ADMIN_EMAIL` | you@email.com | Alert notifications recipient |

Resource naming pattern: `{company}-{instance}-{resource}`
- S3: `tmx-dev-raw-docs`, `tmx-dev-decision-docs`
- Lambda: `tmx-dev-query-fn`, `tmx-dev-chunking-fn`
- DynamoDB: `tmx-dev-documents`, `tmx-dev-pii-vault`

## Deploy to a Different Account

```bash
# Just change these in .env:
AWS_ACCOUNT=<new-account-id>
AWS_REGION=<preferred-region>
INSTANCE_NAME=TST   # or PROD

# Then deploy:
cdk bootstrap
cdk deploy --all
```

No code changes needed.

## Architecture

5 CDK Stacks, 7 design lanes:
- **StorageStack:** S3 buckets, DynamoDB tables, KMS keys
- **VectorStack:** OpenSearch Serverless (vector + BM25 hybrid)
- **IngestionStack:** EventBridge → SQS → Step Functions → Textract → PII Tokenise → Chunk → Embed → Index
- **ApiStack:** Cognito + API Gateway + Query Lambda (RAG orchestrator)
- **ObservabilityStack:** CloudWatch dashboard, alarms, SNS alerts

## Destroy All Resources

```bash
cdk destroy --all --force
```

This removes ALL AWS resources created by this project. You will NOT be charged after destruction.

## Tests

```bash
pytest tests/ -v
```

## License

MIT
