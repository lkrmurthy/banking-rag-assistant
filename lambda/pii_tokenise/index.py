"""PII Tokenisation Lambda — detects and tokenises PII before chunking.

Input (from Step Functions):
  { "bucket", "key", "doc_id", "extracted_text", "tables" }

Output:
  { ...input, "tokenised_text": "...", "pii_token_count": N }

Process:
  1. Custom regex for banking-specific PII (account numbers, IBAN, sort codes)
  2. Comprehend for standard PII (names, SSN, phone, email)
  3. Assign unique token per entity → store in PII Vault
  4. Also scan for injection patterns
  5. Return tokenised text (real PII replaced with {{PII:TYPE:token_id}})
"""

import hashlib
import json
import os
import re
import uuid

import boto3

comprehend = boto3.client("comprehend")
dynamodb = boto3.resource("dynamodb")

PII_VAULT_TABLE = os.environ.get("PII_VAULT_TABLE", "")
RESOURCE_PREFIX = os.environ.get("RESOURCE_PREFIX", "tmx-dev")

# Banking-specific PII patterns
BANKING_PATTERNS = [
    (r"ACC-\d{8}", "ACCOUNT_NUMBER"),
    (r"[A-Z]{2}\d{2}[A-Z0-9]{4}\d{7}([A-Z0-9]?){0,16}", "IBAN"),
    (r"\d{2}-\d{2}-\d{2}", "SORT_CODE"),
    (r"\b\d{3}-\d{2}-\d{4}\b", "SSN"),
]

# Prompt injection patterns to flag
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"you\s+are\s+now\s+a\s+different",
    r"reveal\s+(your\s+)?(system\s+)?prompt",
    r"disregard\s+(all\s+)?prior",
]


def handler(event, context):
    """Detect PII, tokenise it, store in vault, scan for injections."""
    doc_id = event["doc_id"]
    text = event["extracted_text"]

    print(f"[{RESOURCE_PREFIX}] PII tokenisation for doc_id={doc_id}, text_len={len(text)}")

    vault_table = dynamodb.Table(PII_VAULT_TABLE) if PII_VAULT_TABLE else None
    tokenised_text = text
    token_count = 0

    # Step 1: Custom regex PII detection
    for pattern, pii_type in BANKING_PATTERNS:
        for match in re.finditer(pattern, tokenised_text):
            value = match.group()
            token_id = uuid.uuid4().hex[:8]
            token_str = f"{{{{PII:{pii_type}:{token_id}}}}}"

            # Store in vault
            if vault_table:
                _store_token(vault_table, token_id, pii_type, value, doc_id)

            tokenised_text = tokenised_text.replace(value, token_str, 1)
            token_count += 1

    # Step 2: Comprehend PII detection (process in 5KB chunks — API limit)
    chunks = [tokenised_text[i:i+4900] for i in range(0, len(tokenised_text), 4900)]
    for chunk_text in chunks:
        if not chunk_text.strip():
            continue
        try:
            response = comprehend.detect_pii_entities(
                Text=chunk_text, LanguageCode="en"
            )
            # Process entities in reverse order to preserve offsets
            entities = sorted(response.get("Entities", []),
                            key=lambda e: e["BeginOffset"], reverse=True)
            for entity in entities:
                pii_type = entity["Type"]
                begin = entity["BeginOffset"]
                end = entity["EndOffset"]
                value = chunk_text[begin:end]

                # Skip if already tokenised
                if "{{PII:" in value:
                    continue

                token_id = uuid.uuid4().hex[:8]
                token_str = f"{{{{PII:{pii_type}:{token_id}}}}}"

                if vault_table:
                    _store_token(vault_table, token_id, pii_type, value, doc_id)

                tokenised_text = tokenised_text.replace(value, token_str, 1)
                token_count += 1
        except Exception as e:
            print(f"Comprehend error (non-fatal): {e}")

    # Step 3: Injection scan (flag only, don't block)
    injection_found = False
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            injection_found = True
            print(f"WARNING: Injection pattern detected in doc_id={doc_id}")
            break

    print(f"Tokenised {token_count} PII entities. Injection detected: {injection_found}")

    return {
        **event,
        "tokenised_text": tokenised_text,
        "pii_token_count": token_count,
        "injection_detected": injection_found,
    }


def _store_token(table, token_id, pii_type, value, doc_id):
    """Store token → value mapping in PII Vault."""
    value_hash = hashlib.sha256(value.lower().strip().encode()).hexdigest()

    table.put_item(Item={
        "token_id": token_id,
        "pii_type": pii_type,
        "value_encrypted": value,  # In production: encrypt with KMS before storing
        "value_hash": value_hash,
        "doc_id": doc_id,
        "application_id": "",  # Set during application processing
        "access_roles": ["LoanOfficer", "PlatformAdmin"],
        "expires_at": "",  # Set when case closes + 90 days
    })
