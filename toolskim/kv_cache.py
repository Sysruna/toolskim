# SPDX-License-Identifier: Apache-2.0
"""KV-cache preserving tool prefix pinner & pinned turn-boundary observation masker."""
from __future__ import annotations
from typing import Any

def pin_tool_prefix(base_tools: list[dict[str, Any]], dynamic_tools: list[dict[str, Any]], max_pinned: int = 20) -> dict[str, Any]:
    pinned = list(base_tools[:max_pinned])
    pinned_names = {str(t.get("name") or "") for t in pinned}
    appended = [t for t in dynamic_tools if str(t.get("name") or "") not in pinned_names]
    return {"pinnedCount": len(pinned), "appendedCount": len(appended), "tools": pinned + appended}

def mask_turn_observations(messages: list[dict[str, Any]], mask_after: int = 10, mask_min_chars: int = 500) -> list[dict[str, Any]]:
    tool_indices = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    cutoff = max(0, len(tool_indices) - max(0, mask_after))
    to_mask = set(tool_indices[:cutoff])
    out: list[dict[str, Any]] = []
    for i, m in enumerate(messages):
        item = dict(m)
        content = str(item.get("content") or "")
        if i in to_mask and len(content) >= mask_min_chars:
            item["content"] = f"[observation masked: {len(content)} chars]"
            item["masked"] = True
        out.append(item)
    return out
