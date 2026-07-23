# Banking RAG Assistant — Enterprise Knowledge Platform

AWS Generative AI platform for banking & financial services. Uses RAG (Retrieval-Augmented Generation) with multi-agent agentic AI, PII tokenisation vault, and human-in-the-loop decision review.

## Key Design Principles

- **Zero hardcoded values** — no company names, account IDs, emails, passwords, or service endpoints in the code
- **Config-driven** — change only the `.env` file to deploy to any AWS account, any region, any company
- **Portable** — clone from GitHub, set `.env`, deploy. Works in any AWS account without code changes
- **Secure** — PII Vault tokenisation (LLM never sees real PII), 3 KMS keys, RBAC, audit trail
- **Destroyable** — `cdk destroy --all --force` removes everything, zero ongoing charges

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

# 4. Configure your environment (REQUIRED — no defaults in code)
copy .env.example .env
# Edit .env with your values (see Configuration section below)

# 5. Bootstrap CDK (first time per account/region)
cdk bootstrap

# 6. Deploy all stacks
cdk deploy --all --require-approval never

# 7. Destroy when done (avoids charges)
cdk destroy --all --force
```

## Configuration

**All resource names, service connections, and settings are driven by environment variables.**
No code changes are needed between DEV / TST / PROD or between different AWS accounts.

### Required Variables (must be set in .env)

| Variable | Example | Description |
|---|---|---|
| `COMPANY_CODE` | TMX | 3-letter company code (used in ALL resource names) |
| `INSTANCE_NAME` | DEV | Instance identifier: DEV, TST, PROD |
| `AWS_ACCOUNT` | 123456789012 | Target AWS account ID |
| `AWS_REGION` | us-east-1 | Target AWS region |
| `ADMIN_EMAIL` | ops@company.com | Alert notifications recipient (SNS subscription) |

### Optional Variables (have sensible defaults)

| Variable | Default | Description |
|---|---|---|
| `EMBEDDING_MODEL_ID` | amazon.titan-embed-text-v2:0 | Bedrock embedding model |
| `LLM_MODEL_ID` | anthropic.claude-3-sonnet-20240229-v1:0 | Bedrock LLM for generation |
| `OPENSEARCH_MAX_OCU` | 4 | Max OpenSearch Serverless OCU (cost control) |
| `EMBEDDING_CONCURRENCY` | 50 | Lambda reserved concurrency for embeddings |
| `INGESTION_BATCH_SIZE` | 1 | SQS messages per Lambda invocation |
| `DAILY_BUDGET_ALERT` | 30 | AWS Budgets alert threshold (USD/day) |
| `TOKEN_EXPIRY_MINUTES` | 15 | Cognito JWT access token lifetime |

### Resource Naming Pattern

All AWS resources are named: `{company_code}-{instance_name}-{resource_suffix}`

Examples (if COMPANY_CODE=TMX, INSTANCE_NAME=DEV):
- S3 buckets: `tmx-dev-raw-docs`, `tmx-dev-decision-docs`, `tmx-dev-query-log-archive`
- Lambda functions: `tmx-dev-query-fn`, `tmx-dev-chunking-fn`, `tmx-dev-embedding-fn`
- DynamoDB tables: `tmx-dev-documents`, `tmx-dev-pii-vault`, `tmx-dev-query-log`
- CloudFormation stacks: `TMX-DEV-Storage`, `TMX-DEV-Vector`, `TMX-DEV-Ingestion`

### External Service Connections

All external service connections (S3 endpoints, DynamoDB table names, OpenSearch URLs) are:
1. **Injected by CDK at deploy time** as Lambda environment variables
2. **Never hardcoded** in application code
3. **Authenticated via IAM roles** — no passwords, keys, or connection strings in code

If you add external systems (SFTP, third-party APIs), store credentials in **AWS Secrets Manager** and reference the secret name in the `.env` file.

## Deploy to a Different Account / Company

```bash
# Just change these in .env:
COMPANY_CODE=ABC          # Your company's 3-letter code
INSTANCE_NAME=PROD        # Target environment
AWS_ACCOUNT=987654321098  # Target AWS account
AWS_REGION=eu-west-1      # Target region
ADMIN_EMAIL=ops@abc.com   # Alert recipient

# Then deploy (no code changes needed):
cdk bootstrap
cdk deploy --all --require-approval never
```

## Architecture

6 CDK Stacks deploying 25+ AWS services across 7 design lanes:

| Stack | Resources |
|---|---|
| **StorageStack** | 3 KMS keys (auto-rotation), 3 S3 buckets, 8 DynamoDB tables |
| **VectorStack** | OpenSearch Serverless collection (hybrid vector + BM25 search) |
| **IngestionStack** | EventBridge, SQS+DLQ, Step Functions (5 steps, 3x retry), 6 Lambda functions, 2 SNS topics |
| **ApiStack** | Cognito (4 RBAC groups, 15-min JWT), API Gateway (6 routes), Query Lambda |
| **AgentStack** | 4 Bedrock Agents (Supervisor + Compliance + Product + Operations specialists), action groups, aliases |
| **ObservabilityStack** | CloudWatch dashboard, 6 alarms, SNS ops alerts |

### Multi-Agent Architecture

```
User Question
    → Supervisor Agent (classifies domain)
        → Compliance Agent  ─┐
        → Product Agent     ─┼─ run in PARALLEL (3s timeout each)
        → Operations Agent  ─┘
    → Synthesis (merge results, detect contradictions)
    → Answer with citations from all relevant domains
```

- Domain classification via keyword matching (fast, no LLM call needed)
- Parallel invocation using ThreadPoolExecutor with per-agent 3-second timeout
- If only one domain matches, only that specialist runs (no unnecessary calls)
- If agents aren't deployed (e.g., POC), graceful fallback to direct Claude call
- Contradiction detection: flags conflicting info between specialist domains

### Design Lanes

1. **Ingestion** — Upload → Validate → S3 → EventBridge → SQS → Step Functions → Textract → PII Tokenise → Chunk → Embed → Index
2. **Query (RAG)** — PII Tokenise → Cache → Query Expand → Multi-Agent → OpenSearch → Prompt → Claude → Guardrails → Synthesis → De-tokenise → Answer
3. **PII Vault** — Token-to-value mapping, reverse lookup, RBAC de-tokenisation, token expiry
4. **PII-Safe Logging** — Log sanitiser, no PII in any log/trace/history
5. **Human-in-the-Loop** — AI recommends → Officer reviews → Idempotent decision → Immutable audit
6. **Failure Handling** — Retry 3x → DLQ → Alert → STOP (no loops)
7. **Application Status** — DDB Streams → SNS → API retrieval → Agent NL path

## Design Documentation

All design documents are in the `design/` folder:

| File | Description |
|---|---|
| `requirements-document.md` | Full functional & technical requirements (v2.1, matches deployed code) |
| `end-to-end-flow.md` | Step-by-step flow for all 7 pipelines + AWS services list |
| `design-failure-test-cases.md` | 32 design failure test cases (all resolved) |
| `architecture-flow-v2.drawio` | Architecture diagram (open at app.diagrams.net) |
| `generate_diagram.py` | Python script to regenerate the diagram |

## Destroy All Resources

```bash
cdk destroy --all --force
```

This removes ALL AWS resources. Only the CDK bootstrap stack remains (zero cost).
You will NOT be charged after destruction.

## Tests

```bash
pytest tests/ -v
```

10 unit tests verify all stacks synthesize correctly and naming conventions work.

## License

MIT
