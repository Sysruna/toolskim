"""100-line deterministic context slicer and DOM/JSON payload compactor for agent loops."""

from __future__ import annotations

import hashlib
import html.parser
import json
import re
from typing import Any, Dict, List

HARD_MAX_LINES = 100


class _CompactDOMExtractor(html.parser.HTMLParser):
    SKIP_TAGS = frozenset({"script", "style", "svg", "noscript", "template"})

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.lines: List[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t in ("a", "button", "input", "select", "textarea", "h1", "h2", "h3"):
            label = attr_map.get("aria-label") or attr_map.get("name") or attr_map.get("id") or attr_map.get("href") or ""
            if label:
                self.lines.append(f"[{t.upper()}] {label[:100]}")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = re.sub(r"\s+", " ", data).strip()
        if cleaned:
            self.lines.append(cleaned[:180])


def _compact_json_lines(raw: str) -> List[str]:
    obj = json.loads(raw)
    if isinstance(obj, list):
        preview = obj[:15]
        lines = json.dumps({"_listTotal": len(obj), "preview": preview}, indent=2, ensure_ascii=False).splitlines()
        return lines
    if isinstance(obj, dict) and len(raw) > 4000:
        slim: Dict[str, Any] = {}
        for k, v in list(obj.items())[:30]:
            if isinstance(v, list) and len(v) > 5:
                slim[k] = {"_count": len(v), "sample": v[:3]}
            elif isinstance(v, str) and len(v) > 200:
                slim[k] = v[:200] + "..."
            else:
                slim[k] = v
        return json.dumps(slim, indent=2, ensure_ascii=False).splitlines()
    return json.dumps(obj, indent=2, ensure_ascii=False).splitlines()


def slice_context(
    content: str,
    *,
    start_line: int = 1,
    max_lines: int = HARD_MAX_LINES,
    mode: str = "auto",
) -> Dict[str, Any]:
    """Deterministically compact & slice tool output to at most 100 lines."""
    raw = str(content or "")
    raw_digest = "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()
    cap = max(1, min(int(max_lines or HARD_MAX_LINES), HARD_MAX_LINES))
    s_line = max(1, int(start_line or 1))

    eff_mode = mode
    stripped = raw.lstrip()
    if eff_mode == "auto":
        if stripped.startswith(("<html", "<!DOCTYPE", "<!doctype", "<body", "<div", "<main")):
            eff_mode = "html"
        elif stripped.startswith(("{", "[")):
            eff_mode = "json"
        else:
            eff_mode = "text"

    lines: List[str]
    if eff_mode == "html":
        parser = _CompactDOMExtractor()
        parser.feed(raw)
        lines = parser.lines or raw.splitlines()
    elif eff_mode == "json":
        try:
            lines = _compact_json_lines(raw)
        except Exception:
            lines = raw.splitlines()
    else:
        lines = [ln[:240] for ln in raw.splitlines()]

    total_lines = len(lines)
    idx0 = s_line - 1
    window = lines[idx0 : idx0 + cap]
    end_line = idx0 + len(window)
    has_more = end_line < total_lines

    return {
        "mode": eff_mode,
        "startLine": s_line,
        "endLine": end_line,
        "returnedLines": len(window),
        "totalLines": total_lines,
        "maxLinesCap": HARD_MAX_LINES,
        "hasMore": has_more,
        "nextStartLine": (end_line + 1) if has_more else None,
        "rawDigest": raw_digest,
        "slice": "\n".join(window),
    }
