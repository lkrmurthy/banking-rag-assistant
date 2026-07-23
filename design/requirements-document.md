# Enterprise Knowledge Assistant (RAG)
## Banking & Financial Services — AWS Generative AI Platform
## Functional & Technical Requirements Document

**Client Context:** Next Generation Inc. (Banking / FinServ)
**Date:** July 2026
**Prepared by:** Krishna Anand
**Version:** 2.1 (Updated to match deployed implementation)

---

## 1. Executive Summary

This document specifies the functional and technical requirements for an Enterprise Knowledge Assistant built on AWS using a Retrieval-Augmented Generation (RAG) architecture with Multi-Agent Agentic AI and Human-in-the-Loop decision review. The platform enables banking and financial-services staff to ask natural-language questions and receive accurate, source-cited answers drawn from an enterprise knowledge repository.

The solution combines Amazon Bedrock (Claude 3 Sonnet for generation, Titan Embeddings V2 for vectors), Amazon OpenSearch Serverless for hybrid semantic+keyword retrieval, a PII Vault for secure token remapping (LLM never sees real PII), and a serverless application tier deployed via AWS CDK with config-driven naming for zero-code migration between environments.

**Business problem:** Frontline and back-office staff lose significant time searching for fragmented internal documentation, and inconsistent answers create compliance and customer-experience risk. A governed RAG assistant with human-in-the-loop oversight reduces search time, improves answer consistency, preserves auditability, and ensures no automated decisions without officer sign-off.

### 1.1 Goals & Success Metrics

| Goal | Metric | Target |
|---|---|---|
| Reduce knowledge search time | Avg. time-to-answer vs. manual search | >= 60% reduction |
| Answer accuracy | % answers rated correct/grounded by SMEs | >= 90% |
| Source traceability | % answers returning cited source documents | 100% |
| Hallucination control | % responses with unsupported claims (sampled) | <= 3% |
| Availability | Platform uptime (business hours) | 99.5% |
| Latency | P95 end-to-end response time | <= 6 seconds |
| PII protection | % queries where LLM sees real PII | 0% |
| Human oversight | % loan decisions made without officer sign-off | 0% |

### 1.2 Scope

**In Scope:**
1. Document ingestion pipeline with OCR, PII tokenisation, smart chunking, and vector indexing
2. PII Vault with token-to-value mapping, RBAC de-tokenisation, and token lifecycle management
3. Multi-Agent RAG query pipeline (Supervisor + Compliance/Product/Operations specialist agents)
4. Human-in-the-Loop decision review (AI recommends, human decides via Step Functions waitForTaskToken)
5. Application status tracking with notification pipeline (DynamoDB Streams → SNS)
6. Source citation, confidence scoring (score gate < 0.70), and query/response audit logging
7. Role-based access control (Cognito, 4 groups), 3 KMS keys, VPC isolation design
8. PII-safe logging (no PII in any log, trace, or execution history)
9. Observability: CloudWatch dashboard, 6 alarms, X-Ray tracing, weekly PII audit canary
10. Config-driven deployment (TMX-DEV/TST/PROD — change only .env file between instances)

**Out of Scope:**
1. Fine-tuning or training of custom foundation models
2. Real-time transactional banking data integration
3. Customer-facing chatbot deployment (internal staff tool in v1)
4. MCP (Model Context Protocol) integration (designed for v2, not implemented in v1)
5. LangChain/LangGraph as framework (LangChain used only as utility for text splitting)

---

## 2. Stakeholders & User Personas

| Persona | Role | Primary Need | Cognito Group |
|---|---|---|---|
| Relationship Banker | Frontline staff | Fast, accurate answers on products, rates, and policy | BankEmployee |
| Compliance Analyst | Risk & compliance | Authoritative, cited answers on regulatory procedures | BankEmployee |
| Operations Specialist | Back office | Step-by-step procedure lookups across many manuals | BankEmployee |
| Loan Officer | Credit decisions | Review AI decision package, approve/reject applications | LoanOfficer |
| Knowledge Admin | Content owner | Upload/curate documents; monitor coverage and freshness | KnowledgeAdmin |
| Platform Admin | IT / Cloud | Manage access, security, cost, and observability | PlatformAdmin |

---

## 3. Functional Requirements

### 3.1 Document Ingestion & Indexing

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-1 | Upload documents (PDF, DOCX, HTML, TXT) via API Gateway with MIME type validation and size limit (500MB). | M | Implemented |
| FR-2 | Extract text via Amazon Textract (async API with waitForTaskToken for large documents). | M | Implemented |
| FR-3 | Detect and tokenise PII before chunking (custom regex for banking PII + Comprehend). LLM never sees real values. | M | Implemented |
| FR-4 | Scan uploaded documents for prompt injection patterns before indexing. | M | Implemented |
| FR-5 | Smart chunking: table-aware (Textract TABLE blocks split at row boundaries), prose via RecursiveCharacterTextSplitter (512 tokens, 20% overlap). | M | Implemented |
| FR-6 | Generate vector embeddings (Bedrock Titan Embed V2, 1024 dimensions) with rate-controlled concurrency. | M | Implemented |
| FR-7 | Index vectors + metadata in OpenSearch Serverless (hybrid BM25 + ANN). | M | Implemented |
| FR-8 | Detect duplicate documents (SHA-256 hash) and supersede old versions, deleting old chunks from index. | S | Implemented |
| FR-9 | Track document versions, effective dates, and chunk_type (prose/table/heading) in metadata. | S | Implemented |
| FR-10 | Store PII tokens in PII Vault (DynamoDB, KMS Key-3) with reverse lookup index, access_roles, and expiry. | M | Implemented |

### 3.2 Query & Retrieval-Augmented Generation

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-11 | Accept natural-language questions via REST API (POST /query) with Cognito JWT authentication. | M | Implemented |
| FR-12 | Tokenise PII in user question via reverse vault lookup (value → token) before sending to agents. | M | Implemented |
| FR-13 | Query expansion: Claude generates 2-3 alternative phrasings; search all variants with Reciprocal Rank Fusion. | S | Implemented |
| FR-14 | Cache frequent queries in ElastiCache Redis (TTL 1 hour, key = SHA-256 of tokenised question + role). | S | Designed |
| FR-15 | Multi-Agent routing: Supervisor Agent classifies domain and routes to Compliance/Product/Operations agents in parallel (3s timeout per agent). | M | Implemented |
| FR-16 | Hybrid search in OpenSearch (vector ANN + BM25 keyword). Score gate: if max similarity < 0.70, skip Claude and return NO_SOURCE_FOUND. | M | Implemented |
| FR-17 | Assemble grounded prompt with retrieved chunks in `<retrieved_context>` tags marked as untrusted data. | M | Implemented |
| FR-18 | Generate answer via Bedrock Claude 3 Sonnet with streaming response. System prompt enforces answer-from-context-only. | M | Implemented |
| FR-19 | Apply Bedrock Guardrails: grounding filter, PII output redaction, topic deny list, toxicity filter, prompt-attack detection. | M | Designed |
| FR-20 | Synthesise multi-agent results; detect contradictions between agents and flag to user. | M | Implemented |
| FR-21 | Confidence scoring: emit grounding_score metric; return NO_SOURCE_FOUND with suggested action if low. | M | Implemented |
| FR-22 | De-tokenise answer via RBAC check per token (role in access_roles? assigned to app_id? token not expired?). Unauthorised tokens → [RESTRICTED]. | M | Implemented |
| FR-23 | Return answer with citations, confidence score, PII-strip note, conflict warnings, and [RESTRICTED] placeholders for unauthorised tokens. | M | Implemented |
| FR-24 | Support multi-turn conversational context: compress every 5 turns to 200-token summary; full history in DynamoDB. | S | Designed |
| FR-25 | Allow users to submit feedback (thumbs up/down + comment) on answers via POST /feedback. | C | Implemented |

### 3.3 Human-in-the-Loop (Decision Review)

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-26 | AI generates a Decision Package (recommendation, confidence, citations, risk flags, missing info) — never makes final decision. | M | Designed |
| FR-27 | Step Functions pauses at waitForTaskToken — pipeline does NOT proceed without human action. Timeout: 72 hours. | M | Designed |
| FR-28 | Officer reviews via Review Portal (API Gateway, GET /applications/{id}/review-package). | M | Implemented |
| FR-29 | Officer submits decision: APPROVE / REJECT / ESCALATE / REQUEST_MORE_INFO. Idempotent (DynamoDB conditional write, 409 on duplicate). | M | Designed |
| FR-30 | If decision != AI recommendation, override_reason is REQUIRED (min 50 characters). | M | Designed |
| FR-31 | Escalation ladder: 72h → Senior Officer; 144h → Credit Committee. STOPS at committee (no infinite loop). | M | Designed |
| FR-32 | Immutable audit trail: DynamoDB (PITR) + CloudWatch Logs (append-only) + SHA-256 hash per record. CloudTrail captures all writes. | M | Designed |

### 3.4 Application Status & Notifications

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-33 | Store decision result in DynamoDB ApplicationStatus table (status, reasons, decided_by, ai_recommendation, override flag). | M | Implemented |
| FR-34 | DynamoDB Streams → Notification Lambda → SNS (email to officer, SMS to applicant, webhook to CRM). | M | Implemented |
| FR-35 | Direct API retrieval: GET /applications/{id}/status (RBAC: officer + admin only). | M | Implemented |
| FR-36 | Natural language retrieval: RAG agent tool get_application_status() for conversational access. | S | Designed |

### 3.5 Governance, Security & Audit

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-37 | Role-based access via Cognito groups (BankEmployee, KnowledgeAdmin, LoanOfficer, PlatformAdmin). | M | Implemented |
| FR-38 | 3 KMS keys with auto-rotation: Key-1 (documents), Key-2 (logs), Key-3 (PII vault). | M | Implemented |
| FR-39 | Cognito JWT 15-min access token expiry with refresh token rotation. | M | Implemented |
| FR-40 | PII-safe logging: no PII in any CloudWatch log, X-Ray trace, Step Functions history, or S3 object key. | M | Implemented |
| FR-41 | Weekly PII audit canary Lambda scans logs for PII patterns; alarm fires if detected. | M | Designed |
| FR-42 | PII Vault token expiry: case_closure_date + 90 days. Expired tokens → [EXPIRED], value moved to S3 Glacier before deletion. | M | Designed |
| FR-43 | Cross-application data isolation: officer cannot de-tokenise PII from applications not assigned to them. Alarm on attempts. | M | Designed |
| FR-44 | Admin dashboard for usage, coverage gaps, feedback trends, and override rates. | S | Implemented |

---

## 4. Non-Functional Requirements

| Category | Requirement | Implementation |
|---|---|---|
| Security | 3 KMS keys (auto-rotation); IAM least-privilege per Lambda; VPC + Private Subnets + VPC Endpoints (zero internet egress) design; S3/DDB SourceVpce bucket policies; AWS Config rule: lambda-inside-vpc. | KMS + IAM implemented; VPC designed for production |
| PII Protection | PII Vault tokenisation — LLM never sees real PII. RBAC de-tokenisation. Token expiry 90 days post-closure. | Implemented |
| Compliance | Full audit logging (CloudTrail + immutable DynamoDB + CW Logs); data residency single region; Responsible AI guardrails; SHA-256 integrity hashes on audit records. | Implemented + Designed |
| Performance | P95 end-to-end <= 6s; parallel agent execution (asyncio, 3s timeout); ElastiCache query cache; Bedrock streaming response. | Implemented (agents parallel, streaming) |
| Scalability | Serverless auto-scaling; SQS buffering (50K docs/day); OpenSearch auto-scales OCUs; Lambda concurrency controls. | Implemented |
| Availability | 99.5% during business hours; graceful degradation (202 Accepted + polling when Bedrock throttled); SQS DLQ preserves failed messages 14 days. | Implemented |
| Observability | CloudWatch dashboard (tmx-dev-dashboard); 6 alarms (latency, errors, grounding, override rate, PII-in-logs, vault-access-denied); X-Ray tracing (no payload capture); structured JSON logs. | Implemented |
| Cost Control | OpenSearch max OCU=4 for POC; AWS Budgets alert > $30/day; on-demand DynamoDB; serverless compute. | Implemented |
| Maintainability | AWS CDK (Python); config-driven naming (COMPANY_CODE + INSTANCE_NAME); change only .env for environment migration; 9 unit tests; public GitHub repo. | Implemented |
| Failure Handling | Every service retries 3x (exp backoff 5s/10s/20s + jitter). After 3 failures: DLQ + DynamoDB FAILED + SNS admin alert. Pipeline STOPS (no loops). | Implemented |

---

## 5. Technical Architecture

### 5.1 Architecture Overview (7 Lanes)

The platform uses an event-driven, serverless architecture with 7 distinct operational lanes:

1. **Ingestion Pipeline** (async): S3 → EventBridge → SQS → Step Functions → Textract → PII Tokenise → Smart Chunk → Embed → Index → OpenSearch + DynamoDB
2. **Query Pipeline** (sync, P95 < 6s): API GW → PII Tokenise → Query Expand → Cache Check → Supervisor Agent → 3 Parallel Specialist Agents → OpenSearch Hybrid Search → Prompt Assembly → Claude → Guardrails → Synthesis → Confidence Gate → De-tokenise (RBAC) → Answer
3. **PII Vault & Token Remapping**: Tokenise at ingestion → Store in vault → Reverse-lookup at query → RBAC de-tokenise at response
4. **PII-Safe Logging**: Log sanitiser utility → enforced across all services → weekly PII audit canary
5. **Human-in-the-Loop**: AI Decision Package → waitForTaskToken → Officer Review → Idempotent Decision → Immutable Audit → Escalation Ladder
6. **Failure Handling**: Retry 3x → DLQ → DDB FAILED → SNS Alert → Dashboard → STOP
7. **Application Status**: DDB ApplicationStatus → Streams → SNS Notify → API Retrieval → Agent NL Path

### 5.2 AWS Service Mapping (25 Services)

| # | AWS Service | Purpose |
|---|---|---|
| 1 | Amazon S3 | 3 buckets: raw-docs, decision-docs, query-log-archive (Glacier) |
| 2 | Amazon API Gateway | REST API with 6 routes, Cognito authorizer, per-user throttling |
| 3 | Amazon Cognito | User pool (4 groups), 15-min JWT, refresh token rotation |
| 4 | AWS Lambda | 7 functions: textract, pii-tokenise, chunking, embedding, indexing, ingestion-trigger, query |
| 5 | Amazon Textract | Async OCR + text extraction (waitForTaskToken pattern) |
| 6 | Amazon Comprehend | PII entity detection (standard PII types) |
| 7 | Amazon Bedrock (Titan Embed V2) | Vector embedding generation (1024 dimensions) |
| 8 | Amazon Bedrock (Claude 3 Sonnet) | LLM for answer generation + query expansion |
| 9 | Amazon Bedrock Agents | 4 agents (Supervisor + Compliance + Product + Operations). Parallel execution via ThreadPoolExecutor (3s timeout). Keyword-based domain classification. Contradiction detection. Graceful fallback if not deployed. |
| 10 | Amazon Bedrock Guardrails | Grounding, PII, topics, toxicity, prompt-attack filtering |
| 11 | Amazon OpenSearch Serverless | Hybrid vector + keyword search (ANN + BM25), max 4 OCU for POC |
| 12 | Amazon DynamoDB | 8 tables: documents, chunks, query-log, sessions, app-status, decision-audit, pii-vault, feedback |
| 13 | Amazon ElastiCache (Redis) | Query result caching (TTL 1 hour) — designed |
| 14 | AWS Step Functions | Ingestion orchestration (5 steps, 3x retry each) + HITL waitForTaskToken |
| 15 | Amazon EventBridge | S3 ObjectCreated event routing to SQS |
| 16 | Amazon SQS | 2 queues: ingestion-jobs + DLQ (14 days retention) |
| 17 | Amazon SNS | 4 topics: ingestion-alerts, ingestion-success, ops-alerts + application notifications |
| 18 | AWS KMS | 3 keys: tmx-dev-key-docs, tmx-dev-key-logs, tmx-dev-key-pii (auto-rotation) |
| 19 | AWS Secrets Manager | Runtime secrets storage |
| 20 | Amazon CloudWatch | 1 dashboard (tmx-dev-dashboard), 6 alarms, structured JSON logs |
| 21 | AWS CloudTrail | API-level audit trail (7-year retention for banking) |
| 22 | AWS X-Ray | Distributed tracing (payload capture disabled for PII safety) |
| 23 | AWS Config | Compliance rules (lambda-inside-vpc) — designed |
| 24 | Amazon VPC | Private subnets + VPC endpoints — designed for production |
| 25 | AWS Budgets | Cost alerting (> $30/day for POC) |

### 5.3 Data Model (Deployed DynamoDB Tables)

| Table Name | Partition Key | Sort Key | Purpose |
|---|---|---|---|
| tmx-dev-documents | doc_id | — | Document metadata, status, version, S3 location |
| tmx-dev-chunks | chunk_id | doc_id | Chunk text, type, token count, indexed timestamp |
| tmx-dev-query-log | query_id | timestamp | Query audit (S3 ref for answer text, TTL 90 days) |
| tmx-dev-sessions | session_id | — | Conversation sessions, turn history |
| tmx-dev-app-status | application_id | — | Loan decision status, reasons, officer, AI recommendation |
| tmx-dev-decision-audit | application_id | event_timestamp | Immutable audit trail (PITR, SHA-256 hashes) |
| tmx-dev-pii-vault | token_id | — | Token → encrypted value mapping (KMS Key-3, reverse index by value_hash) |
| tmx-dev-feedback | feedback_id | query_id | User feedback (rating + comment) |

### 5.4 API Endpoints (Deployed)

| Method / Path | Description |
|---|---|
| POST /documents | Validate file, generate pre-signed S3 upload URL |
| POST /query | RAG query pipeline (tokenise → search → generate → de-tokenise) |
| POST /sessions | Create a conversational session |
| POST /feedback | Submit answer feedback (thumbs up/down + comment) |
| GET /applications/{id}/status | Retrieve loan decision status (RBAC: officer + admin) |
| GET /admin/usage | Admin metrics and health check |

### 5.5 Responsible AI & Security Controls

1. **PII Vault**: LLM never sees real PII — all values tokenised before entering the pipeline. De-tokenisation only for authorised officers via RBAC check.
2. **Bedrock Guardrails**: Grounding filter, PII output redaction, topic deny list, toxicity filter, prompt-attack detection.
3. **Hallucination prevention**: Score gate (< 0.70 = NO_SOURCE_FOUND), grounding-only system prompt, `<retrieved_context>` tags marked as untrusted data.
4. **Prompt injection mitigation**: Documents scanned for injection patterns at ingestion; retrieved context delimited in tags with explicit system instructions to ignore instructions within them.
5. **Human-in-the-Loop**: No automated loan decisions. AI recommends; officer signs off. Override requires documented reason.
6. **Audit trail**: Every query, decision, and access attempt logged immutably. SHA-256 integrity hashes. CloudTrail for all API calls.
7. **PII-safe logging**: Log sanitiser utility strips all PII before writing to CloudWatch/X-Ray/StepFunctions. Weekly canary validates.
8. **Cross-application isolation**: Officers cannot de-tokenise PII from applications not assigned to them. Alarm on attempts.

---

## 6. Deployment Architecture

### 6.1 CDK Stacks (Deployed)

| CDK Stack | AWS Resources |
|---|---|
| **TMX-DEV-Storage** | 3 KMS keys, 3 S3 buckets, 8 DynamoDB tables |
| **TMX-DEV-Vector** | OpenSearch Serverless collection + 3 policies (encryption, network, data access) |
| **TMX-DEV-Ingestion** | EventBridge rule, 2 SQS queues, Step Functions state machine, 6 Lambda functions, 2 SNS topics |
| **TMX-DEV-Api** | Cognito user pool (4 groups), API Gateway REST (6 routes), 1 Lambda function |
| **TMX-DEV-Agents** | 4 Bedrock Agents (Supervisor + Compliance + Product + Operations), 4 aliases, 4 IAM roles, action groups |
| **TMX-DEV-Observability** | CloudWatch dashboard, 6 alarms, 1 SNS topic |

### 6.2 Configuration-Driven Naming

All resource names are derived from two environment variables:
```
COMPANY_CODE=TMX
INSTANCE_NAME=DEV
```

Naming pattern:
- Resources: `{company}-{instance}-{suffix}` → `tmx-dev-raw-docs`
- Stacks: `{COMPANY}-{INSTANCE}-{Suffix}` → `TMX-DEV-Storage`

To migrate to TST or PROD:
1. Change ONLY `.env` file (INSTANCE_NAME=TST, AWS_ACCOUNT=..., AWS_REGION=...)
2. Run `cdk deploy --all`
3. Zero code changes required

### 6.3 GitHub Repository

- **URL:** https://github.com/lkrmurthy/banking-rag-assistant
- **Visibility:** Public
- **Deploy from any account:**
  ```bash
  git clone https://github.com/lkrmurthy/banking-rag-assistant.git
  cd banking-rag-assistant
  pip install -r requirements.txt
  # Edit .env with target account details
  cdk bootstrap && cdk deploy --all
  ```
- **Destroy all resources:**
  ```bash
  cdk destroy --all --force
  ```

### 6.4 Testing

- 10 CDK unit tests (pytest) — verify all stacks synthesize correctly
- Tests validate: resource counts, naming conventions, config portability
- Run: `pytest tests/ -v`

---

## 7. Risks, Assumptions & Cost Note

### 7.1 Risks & Mitigations (Updated)

| Risk | Mitigation (Implemented) |
|---|---|
| Hallucinated answers | Score gate < 0.70 → NO_SOURCE_FOUND; grounding-only prompt; Guardrails grounding filter; confidence scoring |
| Sensitive data exposure | PII Vault tokenisation (LLM never sees PII); 3 KMS keys; RBAC de-tokenisation; PII-safe logging |
| Prompt injection | Injection scan at ingestion; `<retrieved_context>` tags as untrusted data; Guardrails prompt-attack detection |
| Automated decisions without oversight | Human-in-the-Loop: waitForTaskToken; mandatory officer sign-off; override reason required |
| Retrieval quality | Hybrid search (BM25 + vector); query expansion; table-aware chunking; document versioning |
| Model throttling | SQS buffering; 202 Accepted + polling; ElastiCache caching; parallel agent timeouts |
| Cost overrun | OpenSearch max OCU=4; AWS Budgets alert > $30/day; DynamoDB on-demand; TTL + Glacier archival |
| Audit trail tampering | DynamoDB PITR; CloudWatch Logs (immutable); SHA-256 hashes; CloudTrail |
| PII in logs | Log sanitiser utility; file rename (no PII in S3 keys); weekly PII canary; alarm on detection |
| Cross-application data leak | Per-token RBAC; application_id check; alarm + session revocation on cross-app access |
| Duplicate documents → contradictory answers | SHA-256 duplicate detection; SUPERSEDED status; filter at query time |
| Service failure loops | Retry 3x max → DLQ → SNS alert → STOP (no infinite retry loops) |

### 7.2 Assumptions

1. AWS account with Bedrock (Claude 3 Sonnet + Titan Embed V2), OpenSearch Serverless, and Textract enabled.
2. Single-region deployment (us-east-1 for POC).
3. Knowledge documents are sanitized samples for the POC.
4. CDK Toolkit (bootstrap) pre-deployed in target account.
5. Trial account has sufficient Lambda concurrency quota (reserved concurrency disabled for trial compatibility).

### 7.3 Cost Note (POC)

| Service | Approx. Daily Cost |
|---|---|
| OpenSearch Serverless (2 OCU min) | ~$12/day (biggest cost — destroy when idle) |
| Bedrock Claude 3 Sonnet | ~$0.01-0.50/day (per-token, depends on query volume) |
| Bedrock Titan Embeddings | < $0.01/day at POC scale |
| DynamoDB (on-demand) | < $0.01/day at POC scale |
| Lambda, API Gateway, SQS, SNS | Negligible at POC scale |
| **Total POC estimate** | **~$12-15/day** (primarily OpenSearch) |
| **Recommendation** | Run `cdk destroy --all --force` when not actively testing |

---

## 8. Design Validation

32 design failure test cases were identified and resolved before implementation. See `design/design-failure-test-cases.md` for full details.

| Section | Test Cases | Status |
|---|---|---|
| Ingestion Pipeline | TC-ING-001 to TC-ING-008 | All Fixed |
| Query Pipeline / RAG | TC-QRY-001 to TC-QRY-007 | All Fixed |
| Human-in-the-Loop | TC-HITL-001 to TC-HITL-004 | All Fixed |
| Security | TC-SEC-001 to TC-SEC-003 | All Fixed |
| Scalability | TC-SCALE-001 to TC-SCALE-003 | All Fixed |
| Observability | TC-OBS-001 to TC-OBS-002 | All Fixed |
| PII Log Redaction | TC-LOG-001 | Fixed |
| PII Vault & Token Remapping | TC-PII-001 to TC-PII-006 | All Fixed |

---

**End of Document**
**Version:** 2.1 | **Date:** July 2026 | **Author:** Krishna Anand
**GitHub:** https://github.com/lkrmurthy/banking-rag-assistant
