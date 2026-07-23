"""Multi-Agent orchestration module — Supervisor routes to parallel specialists.

This module handles:
1. Domain classification (which specialist(s) to call)
2. Parallel agent invocation (asyncio with per-agent timeout)
3. Response synthesis (merge results, detect contradictions)

Usage from query/index.py:
    from multi_agent import invoke_multi_agent
    result = invoke_multi_agent(question, session_id)
"""

import asyncio
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

import boto3

# Bedrock Agent Runtime client
bedrock_agent_runtime = boto3.client("bedrock-agent-runtime")
bedrock_runtime = boto3.client("bedrock-runtime")

# Agent IDs from environment (injected by CDK)
SUPERVISOR_AGENT_ID = os.environ.get("SUPERVISOR_AGENT_ID", "")
SUPERVISOR_ALIAS_ID = os.environ.get("SUPERVISOR_ALIAS_ID", "")
COMPLIANCE_AGENT_ID = os.environ.get("COMPLIANCE_AGENT_ID", "")
COMPLIANCE_ALIAS_ID = os.environ.get("COMPLIANCE_ALIAS_ID", "")
PRODUCT_AGENT_ID = os.environ.get("PRODUCT_AGENT_ID", "")
PRODUCT_ALIAS_ID = os.environ.get("PRODUCT_ALIAS_ID", "")
OPERATIONS_AGENT_ID = os.environ.get("OPERATIONS_AGENT_ID", "")
OPERATIONS_ALIAS_ID = os.environ.get("OPERATIONS_ALIAS_ID", "")
LLM_MODEL_ID = os.environ.get("LLM_MODEL_ID", "")
RESOURCE_PREFIX = os.environ.get("RESOURCE_PREFIX", "")

# Per-agent timeout in seconds
AGENT_TIMEOUT = 3.0

# Domain keywords for fast classification (before LLM-based classification)
DOMAIN_KEYWORDS = {
    "compliance": [
        "regulation", "regulatory", "basel", "gdpr", "aml", "kyc", "audit",
        "compliance", "risk", "capital requirement", "reporting", "sanctions",
    ],
    "product": [
        "mortgage", "loan", "credit card", "interest rate", "savings", "account",
        "product", "pricing", "eligibility", "overdraft", "deposit", "investment",
    ],
    "operations": [
        "procedure", "process", "onboarding", "complaint", "escalation", "workflow",
        "step by step", "how to", "manual", "operational", "handling", "form",
    ],
}


def invoke_multi_agent(question: str, session_id: str = "") -> Dict:
    """Main entry point — classify domain, route to agents, synthesise results.

    Returns:
        {
            "answer": str,
            "citations": list,
            "agents_called": list,
            "confidence": str,
            "conflict_detected": bool,
        }
    """
    # If agents are not configured, fall back to direct Claude call
    if not SUPERVISOR_AGENT_ID:
        return _fallback_direct_call(question)

    # Step 1: Classify domain(s)
    domains = _classify_domains(question)
    print(f"[{RESOURCE_PREFIX}] Multi-agent: classified domains = {domains}")

    # Step 2: Invoke specialists in parallel
    agent_results = _invoke_specialists_parallel(question, domains, session_id)
    print(f"[{RESOURCE_PREFIX}] Multi-agent: {len(agent_results)} agent(s) responded")

    # Step 3: Synthesise results
    if len(agent_results) == 0:
        return {
            "answer": "I could not find relevant information from any specialist agent.",
            "citations": [],
            "agents_called": domains,
            "confidence": "NO_SOURCE_FOUND",
            "conflict_detected": False,
        }
    elif len(agent_results) == 1:
        # Single agent — return directly
        result = agent_results[0]
        return {
            "answer": result["response"],
            "citations": result.get("citations", []),
            "agents_called": [result["domain"]],
            "confidence": "HIGH",
            "conflict_detected": False,
        }
    else:
        # Multiple agents — synthesise
        return _synthesise_results(question, agent_results)


def _classify_domains(question: str) -> List[str]:
    """Classify which domain(s) a question belongs to.

    Uses fast keyword matching first. Falls back to LLM classification
    only if keywords don't match.
    """
    question_lower = question.lower()
    matched_domains = []

    for domain, keywords in DOMAIN_KEYWORDS.items():
        if any(kw in question_lower for kw in keywords):
            matched_domains.append(domain)

    # If no keyword match, default to all domains (let agents decide)
    if not matched_domains:
        matched_domains = ["compliance", "product", "operations"]

    return matched_domains


def _invoke_specialists_parallel(
    question: str, domains: List[str], session_id: str
) -> List[Dict]:
    """Invoke multiple specialist agents in parallel with timeout.

    Uses ThreadPoolExecutor for parallel execution within Lambda.
    Each agent has a 3-second timeout — if it doesn't respond, we skip it.
    """
    agent_config = {
        "compliance": (COMPLIANCE_AGENT_ID, COMPLIANCE_ALIAS_ID),
        "product": (PRODUCT_AGENT_ID, PRODUCT_ALIAS_ID),
        "operations": (OPERATIONS_AGENT_ID, OPERATIONS_ALIAS_ID),
    }

    results = []

    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {}
        for domain in domains:
            agent_id, alias_id = agent_config.get(domain, ("", ""))
            if agent_id and alias_id:
                future = executor.submit(
                    _invoke_single_agent, agent_id, alias_id, question, domain, session_id
                )
                futures[future] = domain

        # Collect results with timeout
        for future in futures:
            try:
                result = future.result(timeout=AGENT_TIMEOUT)
                if result:
                    results.append(result)
            except Exception as e:
                domain = futures[future]
                print(f"[{RESOURCE_PREFIX}] Agent {domain} timed out or failed: {e}")

    return results


def _invoke_single_agent(
    agent_id: str, alias_id: str, question: str, domain: str, session_id: str
) -> Optional[Dict]:
    """Invoke a single Bedrock Agent and return its response."""
    try:
        response = bedrock_agent_runtime.invoke_agent(
            agentId=agent_id,
            agentAliasId=alias_id,
            sessionId=session_id or f"sess-{uuid.uuid4().hex[:12]}",
            inputText=question,
        )

        # Read the streaming response
        completion = ""
        citations = []

        for event in response.get("completion", []):
            if "chunk" in event:
                chunk = event["chunk"]
                if "bytes" in chunk:
                    completion += chunk["bytes"].decode("utf-8")
                if "attribution" in chunk:
                    for citation in chunk["attribution"].get("citations", []):
                        citations.append({
                            "doc_id": citation.get("generatedResponsePart", {}).get("textResponsePart", {}).get("text", ""),
                            "source": citation.get("retrievedReferences", [{}])[0].get("location", {}).get("s3Location", {}).get("uri", ""),
                        })

        return {
            "domain": domain,
            "response": completion,
            "citations": citations,
        }

    except Exception as e:
        print(f"[{RESOURCE_PREFIX}] Error invoking {domain} agent: {e}")
        return None


def _synthesise_results(question: str, agent_results: List[Dict]) -> Dict:
    """Synthesise responses from multiple agents into one coherent answer.

    Also detects contradictions between agents.
    """
    # Build synthesis prompt
    agent_responses_text = ""
    all_citations = []
    agents_called = []

    for result in agent_results:
        domain = result["domain"]
        agents_called.append(domain)
        all_citations.extend(result.get("citations", []))
        agent_responses_text += f"\n\n--- {domain.upper()} AGENT RESPONSE ---\n{result['response']}"

    synthesis_prompt = f"""You are synthesising responses from multiple specialist agents into one coherent answer.

The user asked: "{question}"

The following specialist agents responded:
{agent_responses_text}

Instructions:
1. Combine the responses into one clear, coherent answer.
2. If agents provide complementary information, merge them naturally.
3. If agents CONTRADICT each other, clearly flag it: "Note: Compliance and Product policies appear to conflict on this point. Please verify with your compliance team."
4. Include all source citations from the specialists.
5. Do not add information beyond what the specialists provided.

Synthesised answer:"""

    # Call Claude for synthesis
    try:
        response = bedrock_runtime.invoke_model(
            modelId=LLM_MODEL_ID,
            contentType="application/json",
            accept="application/json",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 2048,
                "messages": [{"role": "user", "content": synthesis_prompt}],
                "temperature": 0.1,
            }),
        )
        result = json.loads(response["body"].read())
        synthesised_answer = result.get("content", [{}])[0].get("text", "")
    except Exception as e:
        # If synthesis fails, concatenate responses
        synthesised_answer = "\n\n".join(r["response"] for r in agent_results)
        synthesised_answer += f"\n\n[Synthesis note: Could not merge automatically: {e}]"

    # Detect contradiction
    conflict_detected = any(
        word in synthesised_answer.lower()
        for word in ["conflict", "contradict", "inconsistent", "disagree"]
    )

    return {
        "answer": synthesised_answer,
        "citations": all_citations,
        "agents_called": agents_called,
        "confidence": "HIGH" if not conflict_detected else "MEDIUM",
        "conflict_detected": conflict_detected,
    }


def _fallback_direct_call(question: str) -> Dict:
    """Fallback when agents are not configured — single direct Claude call."""
    return {
        "answer": "",  # Caller will use the existing direct-call logic
        "citations": [],
        "agents_called": [],
        "confidence": "FALLBACK",
        "conflict_detected": False,
    }
