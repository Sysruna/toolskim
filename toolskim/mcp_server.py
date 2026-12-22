"""Stateless MCP 2026-07-28 + stdio JSON-RPC 2.0 server for toolskim (with FastMCP-style annotations)."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, TextIO

from . import __version__
from .errors import ToolskimError
from .hybrid_rag import ToolskimIndex
from .slicer import slice_context

MCP_PROTOCOL_VERSION = "2026-07-28"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "toolskim_retrieve",
        "description": "Retrieve Top-K ToS-safe tools via hybrid BM25 + multilingual vector + RRF (k=60) with caller allow-list filtering.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "topK": {"type": "integer", "minimum": 1, "maximum": 20},
                "allowedNamespaces": {"type": "array", "items": {"type": "string"}},
                "denyTools": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "toolskim_expand_schema",
        "description": "Fetch the full SHA-256-pinned inputSchema for a specific tool URN or name.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"urn": {"type": "string"}},
            "required": ["urn"],
            "additionalProperties": False,
        },
    },
    {
        "name": "toolskim_verify_pin",
        "description": "Verify a tool SHA-256 JCS inputSchema digest to detect MCP rug-pull schema drift.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "urn": {"type": "string"},
                "expectedDigest": {"type": "string"},
            },
            "required": ["urn", "expectedDigest"],
            "additionalProperties": False,
        },
    },
    {
        "name": "toolskim_slice_context",
        "description": "Compact and slice tool/HTML/JSON output to at most 100 lines.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "startLine": {"type": "integer", "minimum": 1},
                "maxLines": {"type": "integer", "minimum": 1, "maximum": 100},
                "mode": {"type": "string", "enum": ["auto", "text", "html", "json"]},
            },
            "required": ["content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "toolskim_status",
        "description": "Return index size, sanitized tool count, and RRF retrieval parameters.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


class ToolskimMCPServer:
    def __init__(self, index: ToolskimIndex):
        self.index = index

    def discover_payload(self) -> Dict[str, Any]:
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "stateless": True,
            "contractsVersion": "0.2.2",
            "serverInfo": {
                "name": "toolskim",
                "version": __version__,
                "serviceUrn": f"urn:x-sysruna:adapter:sysruna/toolskim@{__version__}",
            },
            "capabilities": {"tools": {"listChanged": False}, "statelessDiscovery": True},
            "oauthProtectedResource": "/.well-known/oauth-protected-resource",
            "tools": TOOLS,
        }

    def handle_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "notifications/initialized":
            return None
        if method == "server/discover":
            return {"jsonrpc": "2.0", "id": mid, "result": self.discover_payload()}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "serverInfo": {"name": "toolskim", "version": __version__},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            try:
                if name == "toolskim_retrieve":
                    res = self.index.retrieve(
                        str(args.get("query") or ""),
                        top_k=int(args.get("topK") or 5),
                        allowed_namespaces=args.get("allowedNamespaces"),
                        deny_tools=args.get("denyTools"),
                    )
                elif name == "toolskim_expand_schema":
                    full = self.index.get_full_schema(str(args.get("urn") or ""))
                    if not full:
                        raise ToolskimError("Tool URN not found", 404, "tool_not_found", retryable=False)
                    res = full
                elif name == "toolskim_verify_pin":
                    res = self.index.verify_pin(str(args.get("urn") or ""), str(args.get("expectedDigest") or ""))
                elif name == "toolskim_slice_context":
                    res = slice_context(
                        str(args.get("content") or ""),
                        start_line=int(args.get("startLine") or 1),
                        max_lines=int(args.get("maxLines") or 100),
                        mode=str(args.get("mode") or "auto"),
                    )
                elif name == "toolskim_status":
                    res = self.index.stats()
                else:
                    raise ToolskimError(f"Unknown tool: {name}", 404, "unknown_tool", retryable=False)
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False}}
            except ToolskimError as exc:
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(exc.to_problem())}], "isError": True}}
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}}

    def serve_stdio(self, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            resp = self.handle_message(json.loads(line))
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                stdout.flush()
