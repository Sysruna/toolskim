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


OFFLOAD_MAX_LINES = 500


def offload_large_output(
    content: str,
    *,
    max_lines: int = OFFLOAD_MAX_LINES,
    max_chars: int = 4000,
) -> Dict[str, Any]:
    """Return offload pointer metadata + 3-line head summary when output exceeds limits."""
    raw = str(content or "")
    lines = raw.splitlines()
    digest = "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if len(lines) <= max_lines and len(raw) <= max_chars:
        return {"offloaded": False, "totalLines": len(lines), "totalChars": len(raw), "rawDigest": digest, "preview": raw}
    head = "\n".join(ln[:200] for ln in lines[:3])
    snippet = raw[:min(1800, max_chars)]
    return {
        "offloaded": True,
        "totalLines": len(lines),
        "totalChars": len(raw),
        "rawDigest": digest,
        "headSummary": head,
        "preview": f"{snippet}\n\n[offloaded: {len(lines)} lines / {len(raw)} chars · {digest[:19]}]\n{head}",
    }


def classify_grep_result(
    *,
    exit_code: int,
    matches: List[Dict[str, Any]],
    total_matches: int,
    offset: int = 0,
    limit: int = 50,
    error: str | None = None,
    consecutive_no_match: int = 0,
) -> Dict[str, Any]:
    """Explicit 4-state search result contract (never conflate exit 2 syntax/IO error with no match)."""
    eff_off = max(0, int(offset or 0))
    eff_lim = max(1, min(200, int(limit or 50)))
    if exit_code == 2 or error:
        return {
            "status": "SYNTAX_OR_IO_ERROR",
            "exitCode": 2,
            "totalMatches": 0,
            "offset": eff_off,
            "limit": eff_lim,
            "hasMore": False,
            "matches": [],
            "suggestSemanticFallback": False,
            "error": error or "Search syntax or I/O error",
        }
    if total_matches == 0 or exit_code == 1:
        return {
            "status": "NO_MATCH",
            "exitCode": 1,
            "totalMatches": 0,
            "offset": eff_off,
            "limit": eff_lim,
            "hasMore": False,
            "matches": [],
            "suggestSemanticFallback": int(consecutive_no_match or 0) + 1 >= 2,
        }
    if eff_off >= total_matches:
        return {
            "status": "PAGINATION_END",
            "exitCode": 0,
            "totalMatches": total_matches,
            "offset": eff_off,
            "limit": eff_lim,
            "hasMore": False,
            "matches": [],
            "suggestSemanticFallback": False,
        }
    return {
        "status": "MATCH_FOUND",
        "exitCode": 0,
        "totalMatches": total_matches,
        "offset": eff_off,
        "limit": eff_lim,
        "hasMore": eff_off + len(matches) < total_matches,
        "matches": matches,
        "suggestSemanticFallback": False,
    }


def safe_grep_documents(
    documents: Dict[str, str],
    pattern: str,
    *,
    ignore_case: bool = True,
    offset: int = 0,
    limit: int = 50,
    consecutive_no_match: int = 0,
) -> Dict[str, Any]:
    """Deterministic regex grep over in-memory document map returning 4-state contract."""
    if not pattern:
        return classify_grep_result(exit_code=2, matches=[], total_matches=0, offset=offset, limit=limit, error="Empty pattern")
    try:
        rx = re.compile(pattern, re.IGNORECASE if ignore_case else 0)
    except re.error as exc:
        return classify_grep_result(exit_code=2, matches=[], total_matches=0, offset=offset, limit=limit, error=f"Invalid regex: {exc}")
    all_matches: List[Dict[str, Any]] = []
    for doc_path, body in sorted(documents.items()):
        for idx, line in enumerate(str(body or "").splitlines(), start=1):
            if rx.search(line):
                all_matches.append({"path": doc_path, "line": idx, "text": line[:240]})
                if len(all_matches) >= 2000:
                    break
        if len(all_matches) >= 2000:
            break
    eff_off = max(0, int(offset or 0))
    eff_lim = max(1, min(200, int(limit or 50)))
    return classify_grep_result(
        exit_code=0 if all_matches else 1,
        matches=all_matches[eff_off : eff_off + eff_lim],
        total_matches=len(all_matches),
        offset=eff_off,
        limit=eff_lim,
        consecutive_no_match=consecutive_no_match,
    )
