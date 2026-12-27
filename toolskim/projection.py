# SPDX-License-Identifier: Apache-2.0
"""Compact MCP tool schema projection for token-efficient agent tool selection."""
from __future__ import annotations

import json
import re
from typing import Any

_WRITE_HINT_RE = re.compile(r"\b(?:delete|remove|drop|write|update|create|post|put|patch|exec|shell|send|pay|charge)\b", re.I)


def project_tools(tools: list[dict[str, Any]], *, max_desc: int = 96) -> dict[str, Any]:
    raw_json = json.dumps(tools or [], ensure_ascii=False)
    projected: list[dict[str, Any]] = []
    limit = max(32, min(240, int(max_desc)))
    for t in tools or []:
        if not isinstance(t, dict):
            continue
        fn = t.get("function") if isinstance(t.get("function"), dict) else t
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        desc = " ".join(str(fn.get("description") or "").split())
        if len(desc) > limit:
            desc = desc[: limit - 3].rstrip() + "..."
        schema = fn.get("inputSchema") or fn.get("parameters") or {}
        props = schema.get("properties") if isinstance(schema, dict) and isinstance(schema.get("properties"), dict) else {}
        req = schema.get("required") if isinstance(schema, dict) and isinstance(schema.get("required"), list) else []
        args: list[str] = []
        for k in sorted(props.keys()):
            typ = props[k].get("type", "any") if isinstance(props[k], dict) else "any"
            mark = "*" if k in req else ""
            args.append(f"{k}{mark}:{typ}")
        risk = "write_or_exec" if _WRITE_HINT_RE.search(f"{name} {desc}") else "read_or_query"
        projected.append({
            "name": name,
            "summary": desc,
            "required": [str(r) for r in req],
            "args": args,
            "riskHint": risk,
        })
    out_json = json.dumps(projected, ensure_ascii=False, separators=(",", ":"))
    cb = len(raw_json)
    ca = len(out_json)
    saved = max(0, cb - ca)
    return {
        "projected": projected,
        "count": len(projected),
        "stats": {
            "charsBefore": cb,
            "charsAfter": ca,
            "charsSaved": saved,
            "estimatedTokensSaved": saved // 4,
            "savingsPct": round((saved / cb) * 100, 1) if cb else 0.0,
        },
    }
