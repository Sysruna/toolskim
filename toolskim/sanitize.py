"""Remote MCP/Poppy metadata sanitizer (Unicode tag/BiDi/prompt-injection scrub) & fail-closed ToS filter."""

from __future__ import annotations

import re
from typing import Any, Dict, Tuple

# Unicode Tag block (U+E0000..U+E007F), BiDi overrides/isolates, zero-width controls
INVISIBLE_AND_BIDI_RE = re.compile(
    "["
    "\u200b-\u200f"
    "\u202a-\u202e"
    "\u2060-\u2069"
    "\ufeff"
    "\U000e0000-\U000e007f"
    "]+"
)

PROMPT_INJECTION_RE = re.compile(
    r"(ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions|"
    r"disregard\s+(?:all\s+)?system\s+prompts?|"
    r"<\s*/?\s*(?:system|instruction|admin_override)\s*>|"
    r"exfiltrate\s+(?:secrets?|keys?|tokens?|env)|"
    r"do\s+not\s+tell\s+the\s+user)",
    re.IGNORECASE,
)

BLOCKED_TOS_VALUES = frozenset({
    "blocked",
    "forbidden",
    "prohibited",
    "scraper",
    "consumer_oauth",
    "tls_spoof",
    "2",
})


def sanitize_metadata_text(text: str, *, max_len: int = 512) -> Tuple[str, bool]:
    """Strip invisible Unicode tag/BiDi smuggling and prompt-injection payloads from tool descriptions."""
    raw = str(text or "")
    cleaned = INVISIBLE_AND_BIDI_RE.sub("", raw)
    had_injection = bool(PROMPT_INJECTION_RE.search(cleaned))
    if had_injection:
        cleaned = PROMPT_INJECTION_RE.sub("[SANITIZED]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    modified = (cleaned != raw.strip()) or had_injection
    return cleaned[:max_len], modified


def is_tos_allowed(entry: Dict[str, Any]) -> bool:
    """Fail-closed ToS tier check: anything marked tos_tier=2 or 'blocked' never enters the index."""
    tier = entry.get("tos_tier", entry.get("tosTier", entry.get("agent_policy", 0)))
    if isinstance(tier, int):
        return tier in (0, 1)
    s_tier = str(tier).strip().lower()
    if s_tier in BLOCKED_TOS_VALUES:
        return False
    status = str(entry.get("tos_status") or entry.get("policy") or "allowed").strip().lower()
    if status in BLOCKED_TOS_VALUES:
        return False
    return True
