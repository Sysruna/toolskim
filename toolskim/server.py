"""HTTP API server for toolskim (Hybrid BM25+Vector+RRF Tool RAG, 100-line context slicer, MCP 2026-07-28)."""

from __future__ import annotations

import hmac
import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Tuple

from . import __version__
from .errors import ToolskimError
from .projection import project_tools
from .hybrid_rag import ToolskimIndex
from .mcp_server import ToolskimMCPServer
from .slicer import offload_large_output, safe_grep_documents, slice_context


def build_manifest() -> Dict[str, Any]:
    return {
        "name": "toolskim",
        "service_urn": f"urn:x-sysruna:adapter:sysruna/toolskim@{__version__}",
        "version": __version__,
        "contracts_version": "0.2.2",
        "mcp_protocol_version": "2026-07-28",
        "status": "public",
        "layer": "discovery",
        "repository": "https://github.com/Sysruna/toolskim",
        "license": "Apache-2.0",
        "summary": "Hybrid BM25 + multilingual vector + RRF (k=60) Tool RAG and 100-line context compression harness.",
        "interfaces": ["http", "mcp"],
        "healthPath": "/health",
        "mcpEndpoint": "/mcp",
        "authModes": ["bearer", "ufq-id", "oauth2.1"],
        "readyPath": "/ready",
        "mcpTools": ["toolskim_retrieve", "toolskim_expand_schema", "toolskim_verify_pin", "toolskim_slice_context", "toolskim_status"],
    }


class _ToolskimServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        addr: Tuple[str, int],
        handler_cls,
        index: ToolskimIndex,
        *,
        api_token: Optional[str] = None,
        ufq_verifier: Optional[Callable[[str, str], bool]] = None,
    ):
        self.index = index
        self.mcp = ToolskimMCPServer(index)
        self.api_token = api_token
        self.ufq_verifier = ufq_verifier
        super().__init__(addr, handler_cls)


class ToolskimHandler(BaseHTTPRequestHandler):
    server: _ToolskimServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _base_url(self) -> str:
        proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",", 1)[0].strip()
        host = (self.headers.get("Host") or "localhost").strip()
        return f"{proto}://{host}"

    def _send(self, status: int, obj: Dict[str, Any], content_type: str = "application/json; charset=utf-8", extra_headers: Optional[Dict[str, str]] = None) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for hk, hv in (extra_headers or {}).items():
            self.send_header(hk, hv)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        if n > 1_048_576:
            raise ToolskimError("Payload too large", 413, "payload_too_large", "Payload Too Large", retryable=False)
        try:
            obj = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception as exc:
            raise ToolskimError("Invalid JSON body", 400, "invalid_json", "Bad Request", retryable=False) from exc
        if not isinstance(obj, dict):
            raise ToolskimError("JSON body must be an object", 400, "invalid_json", "Bad Request", retryable=False)
        return obj

    def _check_auth(self) -> None:
        ufq_id = (self.headers.get("X-UFQ-ID") or "").strip()
        ufq_sess = (self.headers.get("X-UFQ-Session") or "").strip()
        if ufq_id or ufq_sess:
            if self.server.ufq_verifier and self.server.ufq_verifier(ufq_sess, ufq_id):
                return
            raise ToolskimError("Invalid UFQ-ID session", 401, "unauthorized", "Unauthorized", retryable=False)
        if self.server.api_token:
            auth = (self.headers.get("Authorization") or "").strip()
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not hmac.compare_digest(tok, self.server.api_token):
                raise ToolskimError("Authentication required", 401, "unauthorized", "Unauthorized", retryable=False)

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            if method == "GET" and path in ("/health", "/healthz"):
                st = self.server.index.stats()
                self._send(200, {"ok": True, "service": "toolskim", "version": __version__, "contractsVersion": "0.2.2", "totalTools": st["totalTools"]})
                return
            if method == "GET" and path in ("/ready", "/readyz"):
                st = self.server.index.stats()
                self._send(200, {"ok": True, "ready": True, "service": "toolskim", "version": __version__, "totalTools": st["totalTools"]})
                return
            if method == "GET" and path == "/.well-known/sysruna-service.json":
                self._send(200, build_manifest())
                return
            if method == "GET" and path == "/.well-known/oauth-protected-resource":
                self._send(200, {
                    "resource": self._base_url(),
                    "bearer_methods_supported": ["header"],
                    "scopes_supported": ["toolskim:retrieve", "toolskim:index"],
                    "mcp_protocol_version": "2026-07-28",
                    "resource_documentation": "https://github.com/Sysruna/toolskim",
                })
                return
            if method == "POST" and path == "/mcp":
                body = self._read_json()
                if body.get("method") != "server/discover":
                    self._check_auth()
                resp = self.server.mcp.handle_message(body)
                self._send(200, resp or {"jsonrpc": "2.0", "result": None})
                return

            self._check_auth()
            if method == "GET" and path == "/v1/tools/stats":
                self._send(200, self.server.index.stats())
                return
            if method == "POST" and path == "/v1/tools/index":
                body = self._read_json()
                tools = body.get("tools")
                if not isinstance(tools, list):
                    raise ToolskimError("Field 'tools' must be a list", 400, "invalid_tools", "Bad Request", retryable=False)
                res = self.server.index.index_tools(
                    tools,
                    default_namespace=str(body.get("namespace") or "catalog"),
                    source=str(body.get("source") or "api"),
                )
                self._send(200, res)
                return
            if method == "POST" and path == "/v1/tools/retrieve":
                body = self._read_json()
                q = str(body.get("query") or "").strip()
                if not q:
                    raise ToolskimError("Field 'query' is required", 400, "missing_query", "Bad Request", retryable=False)
                self._send(200, self.server.index.retrieve(
                    q,
                    top_k=int(body.get("topK") or 5),
                    allowed_namespaces=body.get("allowedNamespaces"),
                    deny_tools=body.get("denyTools"),
                ))
                return
            if method == "POST" and path == "/v1/tools/verify-pin":
                body = self._read_json()
                self._send(200, self.server.index.verify_pin(str(body.get("urn") or ""), str(body.get("expectedDigest") or "")))
                return
            if method == "POST" and path == "/v1/tools/expand":
                body = self._read_json()
                full = self.server.index.get_full_schema(str(body.get("urn") or ""))
                if not full:
                    raise ToolskimError("Tool URN not found", 404, "tool_not_found", "Not Found", retryable=False)
                self._send(200, full)
                return
            if method == "POST" and path == "/v1/context/grep":
                body = self._read_json()
                docs = body.get("documents")
                if not isinstance(docs, dict):
                    docs = {"input": str(body.get("text") or "")}
                self._send(200, safe_grep_documents(
                    docs,
                    str(body.get("pattern") or ""),
                    ignore_case=bool(body.get("ignoreCase", True)),
                    offset=int(body.get("offset") or 0),
                    limit=int(body.get("limit") or 50),
                    consecutive_no_match=int(body.get("consecutiveNoMatch") or 0),
                ))
                return
            if method == "POST" and path == "/v1/context/offload":
                body = self._read_json()
                self._send(200, offload_large_output(
                    str(body.get("content") or ""),
                    max_lines=int(body.get("maxLines") or 500),
                    max_chars=int(body.get("maxChars") or 4000),
                ))
                return
            if method == "POST" and path == "/v1/context/slice":
                body = self._read_json()
                self._send(200, slice_context(
                    str(body.get("content") or ""),
                    start_line=int(body.get("startLine") or 1),
                    max_lines=int(body.get("maxLines") or 100),
                    mode=str(body.get("mode") or "auto"),
                ))
                return
            if method == "POST" and path == "/v1/tools/project":
                body = self._read_json()
                tools_in = body.get("tools")
                if not isinstance(tools_in, list):
                    raise ToolskimError("Field 'tools' must be a list", 400, "invalid_tools", "Bad Request", retryable=False)
                self._send(200, project_tools(tools_in, max_desc=int(body.get("maxDesc") or 96)))
                return
            raise ToolskimError("Not found", 404, "not_found", "Not Found", retryable=False)
        except ToolskimError as exc:
            extra = {"WWW-Authenticate": 'Bearer realm="toolskim"'} if exc.status == 401 else None
            self._send(exc.status, exc.to_problem(path), content_type="application/problem+json; charset=utf-8", extra_headers=extra)
        except Exception:
            err = ToolskimError("Internal server error", 500, "internal_error", "Internal Server Error", retryable=True)
            self._send(500, err.to_problem(path), content_type="application/problem+json; charset=utf-8")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")


def create_server(index: ToolskimIndex, host: str = "127.0.0.1", port: int = 8795, **kwargs: Any) -> _ToolskimServer:
    return _ToolskimServer((host, port), ToolskimHandler, index, **kwargs)
