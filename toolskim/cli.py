"""CLI entrypoint for toolskim with optional live agentapis catalog bootstrap."""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from typing import Any, Dict, List

from .hybrid_rag import ToolskimIndex
from .mcp_server import ToolskimMCPServer
from .server import create_server

DEFAULT_SEED_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "kaged.exec_echo",
        "namespace": "sysruna",
        "version": "0.2.2",
        "description": "Execute a safe isolated argv command inside kaged sandbox and emit a v0.2.2 JCS receipt.",
        "tags": ["sandbox", "exec", "runner", "receipt", "격리", "명령실행"],
        "tos_tier": 0,
        "inputSchema": {
            "type": "object",
            "required": ["argv"],
            "properties": {
                "argv": {"type": "array", "items": {"type": "string"}, "description": "Command and arguments without shell expansion."},
                "timeoutSec": {"type": "number", "description": "Maximum wall-clock execution time in seconds."},
            },
        },
    },
    {
        "name": "github.get_file_contents",
        "namespace": "github",
        "version": "0.2.2",
        "description": "Read repository file contents via official GitHub REST/MCP API.",
        "tags": ["github", "repository", "code", "깃허브", "저장소"],
        "tos_tier": 0,
        "inputSchema": {
            "type": "object",
            "required": ["repo", "path"],
            "properties": {
                "repo": {"type": "string", "description": "Owner/repo slug."},
                "path": {"type": "string", "description": "Repository-relative file path."},
            },
        },
    },
    {
        "name": "weather.current_forecast",
        "namespace": "open-meteo",
        "version": "0.2.2",
        "description": "Query official Open-Meteo weather forecast and temperature for a city or coordinates.",
        "tags": ["weather", "forecast", "climate", "날씨", "기상", "예보"],
        "tos_tier": 0,
        "inputSchema": {
            "type": "object",
            "required": ["latitude", "longitude"],
            "properties": {
                "latitude": {"type": "number"},
                "longitude": {"type": "number"},
            },
        },
    },
    {
        "name": "calendar.list_events",
        "namespace": "workspace",
        "version": "0.2.2",
        "description": "List upcoming schedule events and calendar availability via official OAuth 2.1 API.",
        "tags": ["calendar", "schedule", "event", "일정", "캘린더", "약속"],
        "tos_tier": 0,
        "inputSchema": {
            "type": "object",
            "required": ["dateFrom"],
            "properties": {
                "dateFrom": {"type": "string"},
                "dateTo": {"type": "string"},
            },
        },
    },
]


def _bootstrap_from_url(index: ToolskimIndex, catalog_url: str) -> None:
    try:
        req = urllib.request.Request(catalog_url, headers={"Accept": "application/json", "User-Agent": "toolskim/0.2.2"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        entries = data.get("apis") or data.get("entries") or data.get("tools") or data.get("items") or (data if isinstance(data, list) else [])
        normalized: List[Dict[str, Any]] = []
        for item in entries:
            if not isinstance(item, dict):
                continue
            normalized.append({
                "name": item.get("id") or item.get("name") or "",
                "namespace": item.get("category") or "agentapis",
                "version": "0.2.2",
                "description": item.get("description") or item.get("summary") or "",
                "tags": item.get("tags") or item.get("capabilities") or [],
                "tos_tier": item.get("tos_tier", 0),
                "tos_status": item.get("agent_policy") or item.get("tos_status") or "allowed",
                "endpoint": item.get("base_url") or item.get("docs_url") or "",
                "inputSchema": item.get("inputSchema") or {
                    "type": "object",
                    "properties": {"query": {"type": "string", "description": "Structured request payload"}},
                },
            })
        if normalized:
            index.index_tools(normalized, default_namespace="agentapis", source="agentapis")
    except Exception:
        pass


def main() -> int:
    p = argparse.ArgumentParser(prog="toolskim", description="Hybrid BM25 + vector + RRF Tool RAG & 100-line context harness.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("serve")
    sp.add_argument("--host", default=os.environ.get("TOOLSKIM_HOST", "127.0.0.1"))
    sp.add_argument("--port", type=int, default=int(os.environ.get("TOOLSKIM_PORT", "8795")))
    sub.add_parser("mcp")
    args = p.parse_args()

    idx = ToolskimIndex()
    idx.index_tools(DEFAULT_SEED_TOOLS, default_namespace="sysruna", source="seed")
    cat_url = os.environ.get("TOOLSKIM_CATALOG_URL", "").strip()
    if cat_url:
        _bootstrap_from_url(idx, cat_url)

    if args.cmd == "mcp":
        ToolskimMCPServer(idx).serve_stdio()
        return 0
    srv = create_server(idx, host=args.host, port=args.port, api_token=os.environ.get("TOOLSKIM_API_TOKEN") or None)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
