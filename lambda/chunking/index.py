"""Chunking Lambda — splits tokenised text into semantic chunks.

Input (from Step Functions):
  { ..., "tokenised_text": "...", "tables": [...], "doc_id": "..." }

Output:
  { ..., "chunks": [{"chunk_id", "text", "chunk_type", "token_count"}] }

Uses simple recursive character splitting (no LangChain dependency in Lambda).
For production: add LangChain layer with RecursiveCharacterTextSplitter.
"""

import os
import uuid

RESOURCE_PREFIX = os.environ.get("RESOURCE_PREFIX", "tmx-dev")
CHUNK_SIZE = 512  # tokens (approx 4 chars per token)
CHUNK_OVERLAP = 0.20  # 20% overlap
CHAR_CHUNK_SIZE = CHUNK_SIZE * 4  # approximate chars
CHAR_OVERLAP = int(CHAR_CHUNK_SIZE * CHUNK_OVERLAP)


def handler(event, context):
    """Split tokenised text into chunks with metadata."""
    doc_id = event["doc_id"]
    text = event["tokenised_text"]

    print(f"[{RESOURCE_PREFIX}] Chunking doc_id={doc_id}, text_len={len(text)}")

    chunks = []

    # Split by paragraphs first, then merge into ~512 token chunks
    paragraphs = text.split("\n\n")
    current_chunk = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        if len(current_chunk) + len(para) + 2 <= CHAR_CHUNK_SIZE:
            current_chunk += ("\n\n" + para if current_chunk else para)
        else:
            # Save current chunk
            if current_chunk:
                chunks.append(_make_chunk(current_chunk, doc_id, "prose"))

            # If paragraph itself is too long, split it
            if len(para) > CHAR_CHUNK_SIZE:
                sub_chunks = _split_long_text(para, doc_id)
                chunks.extend(sub_chunks)
                current_chunk = ""
            else:
                # Start new chunk with overlap from previous
                overlap_text = current_chunk[-CHAR_OVERLAP:] if current_chunk else ""
                current_chunk = overlap_text + "\n\n" + para if overlap_text else para

    # Don't forget the last chunk
    if current_chunk.strip():
        chunks.append(_make_chunk(current_chunk, doc_id, "prose"))

    print(f"Created {len(chunks)} chunks")

    return {
        **event,
        "chunks": chunks,
        "chunk_count": len(chunks),
    }


def _make_chunk(text, doc_id, chunk_type):
    """Create a chunk dict with metadata."""
    return {
        "chunk_id": f"chk-{uuid.uuid4().hex[:12]}",
        "doc_id": doc_id,
        "text": text.strip(),
        "chunk_type": chunk_type,
        "token_count": len(text) // 4,  # approximate
    }


def _split_long_text(text, doc_id):
    """Split text that exceeds chunk size using character boundaries."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + CHAR_CHUNK_SIZE

        # Try to break at sentence boundary
        if end < len(text):
            last_period = text.rfind(".", start, end)
            if last_period > start + CHAR_CHUNK_SIZE // 2:
                end = last_period + 1

        chunk_text = text[start:end].strip()
        if chunk_text:
            chunks.append(_make_chunk(chunk_text, doc_id, "prose"))

        start = end - CHAR_OVERLAP  # overlap

    return chunks
