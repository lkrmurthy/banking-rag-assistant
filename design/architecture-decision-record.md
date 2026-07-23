# Architecture Decision Record (ADR)
## Banking RAG Assistant — Enterprise Knowledge Platform

**Project:** Banking RAG Assistant
**Date:** July 2026
**Author:** Krishna Anand
**Status:** Approved — implemented and tested

---

## Purpose

This document explains **why** each architecture decision was made. Every choice optimises for three priorities: banking compliance (PII protection, audit, governance), answer accuracy (no hallucinations, grounded responses), and operational resilience (retry, failover, no silent failures).

---

## ADR-001: OpenSearch Serverless over Aurora pgvector or Pinecone

**Decision:** Amazon OpenSearch Serverless (VECTORSEARCH type) with hybrid BM25 + ANN.
**Alternatives considered:** Aurora PostgreSQL with pgvector, Pinecone, Kendra.

**Why OpenSearch Serverless:**
- **Hybrid search** — combines vector similarity (ANN) with keyword matching (BM25) in a single query. Banking documents use precise terminology ("LTV ratio", "Basel III Section 4.2") where exact keyword match matters alongside semantic similarity
- **Serverless** — auto-scales OCUs based on load. No cluster sizing, no instance management. Pay for what you use
- **AWS-native** — no data leaves the account (banking requirement). Pinecone is a third-party SaaS — data would cross account boundaries
- **No separate embedding pipeline** — stores vectors + original text together. Query returns both the match score and the source text in one call

**Why NOT Aurora pgvector?**
- pgvector requires managing an Aurora cluster (provisioning, patching, connection pooling)
- No built-in hybrid search — you'd need separate full-text index + vector index and manually merge results
- For banking volumes (50K-500K chunks initially), OpenSearch Serverless is simpler to operate

**Why NOT Pinecone?**
- Data sovereignty — banking PHI/PII cannot leave the AWS account boundary. Pinecone is external SaaS
- Additional vendor relationship, BAA requirements, and data processing agreements needed

---

## ADR-002: PII Vault (DynamoDB token mapping) over simple redaction

**Decision:** Tokenise PII before it reaches the LLM. Store reversible token→value mappings in a dedicated DynamoDB table (KMS Key-3). De-tokenise after generation with RBAC check.
**Alternatives considered:** Simple redaction ([REDACTED]), no PII handling, Amazon Macie.

**Why PII Vault:**
- **Simple redaction destroys meaning** — "What happened to [REDACTED]'s application?" is unanswerable. Tokens like `{{PII:PERSON:a3f9c2}}` preserve semantic intent for the LLM while hiding real values
- **Reversible** — after the LLM generates an answer with tokens, authorised users get real values substituted back. Unauthorised users see [RESTRICTED]
- **RBAC per token** — each token is linked to an application_id + access_roles. Officer A cannot see Officer B's client data even if both are in the knowledge base
- **Expiry** — tokens expire 90 days after case closure. Historical PII doesn't persist indefinitely
- **Audit** — every de-tokenisation attempt is logged. Failed attempts trigger alarms

**Why NOT simple redaction?**
- Irreversible — once you replace "John Smith" with "[REDACTED]", the answer is useless to the officer who already knows the client
- No RBAC — all users see the same redacted output regardless of their authorisation level

---

## ADR-003: Multi-Agent (Supervisor + 3 specialists) over single-agent or chain-of-thought

**Decision:** Bedrock Supervisor Agent routes to Compliance/Product/Operations specialists in parallel.
**Alternatives considered:** Single Claude call, sequential chain, LangGraph.

**Why multi-agent:**
- **Domain expertise** — each specialist agent has a focused instruction set and searches only its domain index. A single agent trying to handle compliance AND product AND operations becomes confused and produces worse answers
- **Parallel execution** — 3 agents run simultaneously (ThreadPoolExecutor, 3s timeout). Total time = max(agent times), not sum. Keeps P95 < 6s
- **Multi-domain questions** — "What's the process for a mortgage complaint involving GDPR?" spans Operations + Compliance. Both agents run, results are synthesised
- **Contradiction detection** — if Product and Compliance agents disagree, the synthesis step flags it: "policies may conflict — verify with compliance team"
- **Graceful fallback** — if agents aren't deployed (POC mode), the system automatically falls back to a single direct Claude call. No code change needed

**Why NOT LangGraph?**
- LangGraph requires a long-running container (ECS/Fargate) or Redis state store — additional infrastructure, cost, and complexity
- Bedrock Agents are serverless, AWS-native, and BAA-eligible
- Step Functions already handles orchestration; LangGraph would duplicate that

**Why NOT a single Claude call?**
- Token efficiency — a single call needs ALL context from ALL domains in one prompt (exceeds context window for large KBs)
- No domain filtering — searches entire index instead of relevant subset
- No parallel execution — sequential search + generation takes longer
- No specialised instructions — one prompt can't optimise for both regulatory precision and product feature descriptions

---

## ADR-004: Step Functions waitForTaskToken over polling or webhook for HITL

**Decision:** Step Functions pauses at `waitForTaskToken` until human officer acts.
**Alternatives considered:** Lambda polling DynamoDB, API webhook callback, SQS delay queue.

**Why waitForTaskToken:**
- **No compute cost while waiting** — state machine is paused (no Lambda running, no polling). Human might take 72 hours; you pay nothing during that wait
- **Built-in timeout** — 72h timeout triggers automatic escalation. No custom timer logic needed
- **Exactly-once** — `sendTaskSuccess(taskToken)` resumes the exact execution. No duplicate processing, no race conditions
- **Audit trail** — Step Functions records when it paused, how long it waited, and who resumed it
- **Escalation** — timeout → escalate to senior officer → timeout → escalate to committee → STOP. All declarative in state machine definition

**Why NOT Lambda polling?**
- Lambda would run every 5 minutes for 72 hours checking DynamoDB = 864 invocations × $0.0000002 + unnecessary compute
- Race conditions on "who picked it up first"
- No native timeout/escalation — needs custom scheduling logic

---

## ADR-005: DynamoDB over RDS for all tables

**Decision:** DynamoDB (8 tables, on-demand).
**Alternatives considered:** Aurora PostgreSQL, Aurora Serverless v2.

**Why DynamoDB:**
- **Key-value access patterns** — every query is by doc_id, query_id, session_id, token_id. No complex JOINs across entities
- **Serverless** — zero management, auto-scales from 0 to any throughput
- **PAY_PER_REQUEST** — costs pennies at POC; scales to production without re-architecture
- **Streams** — application status changes trigger notification Lambda automatically
- **PITR** — one-click immutable audit history (banking compliance)
- **TTL** — QueryLog auto-expires after 90 days (with Streams → S3 Glacier archive before deletion)
- **Global tables** — if client needs multi-region DR, it's a checkbox. Aurora would need cross-region replication setup

**When Aurora would be better:**
- Complex analytical queries across multiple entities with JOINs, aggregations, window functions
- If downstream BI tools require SQL/JDBC access
- If the application needed stored procedures or complex transactions spanning 100+ items

---

## ADR-006: 3 KMS keys over 1

**Decision:** Key-1 (documents), Key-2 (logs), Key-3 (PII vault). All with annual auto-rotation.
**Alternatives considered:** Single key, AWS-managed keys (no customer control).

**Why 3 keys:**
- **Blast radius isolation** — compromise of Key-1 exposes documents but not PII vault tokens or audit logs
- **Least-privilege per key** — processing Lambdas get Key-1, observability gets Key-2, de-tokenisation gets Key-3. No Lambda has access to all keys
- **Independent rotation** — can emergency-rotate Key-3 (PII vault) without disrupting document processing or logging
- **Banking compliance** — demonstrates "separation of duties" in encryption. Regulators look for this specifically

**Why NOT AWS-managed keys?**
- No control over rotation schedule, no ability to restrict access via key policy, no cross-account sharing control. Banking compliance requires customer-managed keys with explicit access policies

---

## ADR-007: Bedrock Claude 3 Sonnet over GPT-4 or open-source LLMs

**Decision:** Amazon Bedrock (Claude 3 Sonnet for generation, Titan V2 for embeddings).
**Alternatives considered:** OpenAI GPT-4, self-hosted Llama, Azure OpenAI.

**Why Bedrock Claude:**
- **Data stays in-account** — Bedrock processes data within your AWS account boundary. OpenAI/Azure sends data to their infrastructure — violates banking data sovereignty requirements
- **BAA-eligible** — covered under AWS Business Associate Agreement
- **Best instruction-following** — Claude 3 Sonnet precisely follows "answer only from context" and "never use outside knowledge" — critical for grounding enforcement
- **Serverless** — no endpoints to manage, no GPU instances, no model hosting. Pay per token
- **Swappable** — change `LLM_MODEL_ID` in `.env` for any Bedrock model. Architecture is model-agnostic

**Why Titan V2 for embeddings specifically?**
- 1024 dimensions — good balance of quality vs index size
- Normalised vectors — cosine similarity works directly without post-processing
- AWS-native — no separate API keys or external dependencies
- $0.00002/1K tokens — orders of magnitude cheaper than generation models

---

## ADR-008: ElastiCache Redis for query caching over DynamoDB or no cache

**Decision:** ElastiCache Redis (designed, not deployed in POC) for query result caching.
**Alternatives considered:** DynamoDB with TTL, no caching, CloudFront.

**Why Redis:**
- **Sub-millisecond lookup** — same question within 1 hour returns cached answer instantly. No Bedrock call, no OpenSearch search, no cost
- **TTL per key** — results expire after 1 hour. Stale answers don't persist
- **Reduces Bedrock costs** — frequent questions (top 20% of queries represent 80% of volume) served from cache. At scale, saves ~40% on Claude costs
- **Simple key-value** — cache key = SHA-256(tokenised_question + user_role). No complex cache invalidation logic needed

**Why NOT DynamoDB as cache?**
- DynamoDB minimum latency ~5-10ms vs Redis <1ms. For P95 < 6s target, every millisecond matters when the pipeline has 8+ steps

---

## ADR-009: EventBridge + SQS over direct S3 → Lambda trigger

**Decision:** S3 → EventBridge → SQS (ingestion-jobs + DLQ) → Lambda → Step Functions.
**Alternatives considered:** S3 Event Notification → Lambda directly.

**Why this pattern:**
- **Buffering** — 50,000 documents/day means bursty uploads. SQS absorbs spikes; Lambda processes at controlled rate
- **DLQ** — failed events preserved 14 days for investigation and retry. S3→Lambda directly loses events on failure
- **Decoupling** — EventBridge can route the same event to multiple consumers (audit logger, backup system) without S3 config changes
- **Rate control** — SQS batch size + Lambda reserved concurrency controls how fast we hit Bedrock/Textract. Prevents throttling
- **Visibility** — queue depth metric → CloudWatch alarm → "processing is falling behind" early warning

---

## ADR-010: Config-driven naming over hardcoded or CDK-generated names

**Decision:** All resource names = `{COMPANY_CODE}-{INSTANCE_NAME}-{suffix}` from environment variables.
**Alternatives considered:** Hardcoded "banking-rag-dev-*", CDK auto-generated random names.

**Why config-driven:**
- **Zero-code deployment to any client** — change 2 env vars, run `cdk deploy`. All resource names update. No find-and-replace in code
- **Multi-instance in same account** — TMX-DEV + TMX-TST + TMX-PROD coexist without conflicts
- **Human-readable** — `tmx-dev-pii-vault` instantly tells you company, instance, and purpose. CDK's `TMXDEVStorage-PiiVaultTable45E87EB2` does not
- **Searchable** — filter AWS Console by prefix to see all resources for one instance
- **Interview credibility** — demonstrates production thinking (not just "it works on my laptop")

---

## ADR-011: Retry 3x → DLQ → Alert → STOP over infinite retry or no retry

**Decision:** Every service call retries 3x with exponential backoff (5s/10s/20s + jitter). After 3 failures: DLQ + SNS alert + status=FAILED. Pipeline STOPS.
**Alternatives considered:** No retry (fail immediately), infinite retry (keep trying), circuit breaker.

**Why this pattern:**
- **3 retries handles transient issues** — network blip, Bedrock throttle, OpenSearch OCU scaling. Most transient failures resolve within 20s
- **Exponential backoff + jitter** — prevents thundering herd (100 Lambdas all retrying at the same second)
- **DLQ preserves evidence** — the failed event is kept 14 days. Admin can see exactly what input caused the failure
- **SNS alert** — admin knows immediately (not days later via log review)
- **STOP (not loop)** — infinite retry masks systematic issues (wrong permissions, service down). Stopping and alerting forces human investigation

---

## Summary: Architecture Philosophy

> Every decision optimises for **banking compliance** (PII never reaches the LLM, 3 separate KMS keys, immutable audit, RBAC de-tokenisation), **answer accuracy** (multi-agent with domain experts, hybrid search, score gate at 0.70, grounding-only prompts, human sign-off on decisions), and **operational resilience** (retry 3x, DLQ, SQS buffering, alarms, no infinite loops). Serverless because banking query volumes are unpredictable — zero cost outside business hours. Config-driven because deploying to a new bank should be a meeting about requirements, not a month of code changes.
