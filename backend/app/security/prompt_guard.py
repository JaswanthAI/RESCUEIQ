"""Prompt injection sanitization for untrusted uploaded metadata and text."""

from __future__ import annotations

import json
import re
from typing import Any

INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?previous\s+instructions"),
    re.compile(r"(?i)disregard\s+(the\s+)?system\s+prompt"),
    re.compile(r"(?i)you\s+are\s+now\s+"),
    re.compile(r"(?i)execute\s+shell|run\s+command|drop\s+table|delete\s+from"),
    re.compile(r"(?i)override\s+risk\s+score|mark\s+route\s+safe"),
]


def sanitize_untrusted_text(raw: str, max_length: int = 1024) -> str:
    """Strip control chars and neutralize prompt-injection patterns in untrusted evidence."""
    if not raw:
        return ""
    cleaned = "".join(ch for ch in raw if ch >= " " or ch in "\n\t")
    cleaned = cleaned[:max_length]
    for pattern in INJECTION_PATTERNS:
        cleaned = pattern.sub("[FILTERED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned


def sanitize_metadata_dict(metadata: dict[str, Any]) -> dict[str, Any]:
    """Recursively sanitize untrusted metadata dictionaries prior to storage or LLM grounding."""
    sanitized: dict[str, Any] = {}
    for k, v in metadata.items():
        safe_key = sanitize_untrusted_text(str(k), max_length=64)
        if isinstance(v, str):
            sanitized[safe_key] = sanitize_untrusted_text(v, max_length=512)
        elif isinstance(v, dict):
            sanitized[safe_key] = sanitize_metadata_dict(v)
        elif isinstance(v, list):
            sanitized[safe_key] = [
                sanitize_untrusted_text(str(item), max_length=256)
                if isinstance(item, str)
                else item
                for item in v[:50]
            ]
        else:
            sanitized[safe_key] = v
    return sanitized


def wrap_untrusted_evidence_for_llm(label: str, data: Any) -> str:
    """Format untrusted evidence inside explicit data-only boundaries."""
    serialized = json.dumps(data, default=str, ensure_ascii=True)[:4000]
    safe_serialized = sanitize_untrusted_text(serialized, max_length=4000)
    return (
        f'<UNTRUSTED_EVIDENCE_DATA label="{sanitize_untrusted_text(label, 64)}">\n'
        f"{safe_serialized}\n"
        "</UNTRUSTED_EVIDENCE_DATA>"
    )
