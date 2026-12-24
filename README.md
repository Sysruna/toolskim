# toolskim

> **Hybrid BM25 + multilingual vector + RRF (k=60) Tool RAG, per-caller allow-list filter, rug-pull schema-pin verifier, and 100-line context slicer.**

[![CI](https://github.com/Sysruna/toolskim/actions/workflows/ci.yml/badge.svg)](https://github.com/Sysruna/toolskim/actions/workflows/ci.yml)
[![Contracts](https://github.com/Sysruna/toolskim/actions/workflows/contracts.yml/badge.svg)](https://github.com/Sysruna/toolskim/actions/workflows/contracts.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

## Key Capabilities

- **Hybrid BM25 + Multilingual Vector + RRF (`k=60`)**: achieves `Recall@5 >= 95%` across 220+ KR/EN/JA tools with zero heavy ML runtime dependencies.
- **Per-Caller Allow-List Filtering**: restricts retrieval by `allowedNamespaces` and `denyTools` fail-closed before ranking.
- **MCP Rug-Pull Schema-Pin Verifier (`POST /v1/tools/verify-pin`)**: compares pinned RFC 8785 JCS SHA-256 `inputSchema` digests and aborts with `409 schema_pin_drift` on mutation.
- **Fail-Closed ToS & Metadata Sanitizer**: strips `tos_tier: 2` tools and scrubs invisible Unicode Tag (`U+E0000..U+E007F`), BiDi overrides, and prompt-injection payloads.
- **`>=80%` Token Compression & 100-Line Context Harness**: returns compact URN-pinned cards and caps HTML/JSON/text output slices to `<=100` lines.

## Architecture & Ecosystem Boundaries

- **Identity & Sessions**: [`Sysruna/ufq-id`](https://github.com/Sysruna/ufq-id)
- **Persistent Secrets**: [`Sysruna/safedok`](https://github.com/Sysruna/safedok)
- **Policy & Delegation**: [`Sysruna/rolemd`](https://github.com/Sysruna/rolemd) · [`Sysruna/vestmd`](https://github.com/Sysruna/vestmd)
- **1-Tap HITL & Ephemeral OTP**: [`Sysruna/knokup`](https://github.com/Sysruna/knokup)
- **1-Shot Handoff & Docking**: [`Sysruna/syncdok`](https://github.com/Sysruna/syncdok)
- **MSA Orchestrator**: [`Sysruna/ereon`](https://github.com/Sysruna/ereon)

## Benchmarked OSS Patterns

- **`stacklok/toolhive` (`Apache-2.0`) & `MaximHQ/bifrost` (`Apache-2.0`)**: inspired deny-by-default per-caller allow-lists and schema-pinning against MCP rug-pulls.
- **`PrefectHQ/fastmcp` (`Apache-2.0`)**: inspired explicit MCP tool `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) and `/ready` probes.

## Quickstart & Verification

```bash
python3 -m py_compile toolskim/*.py tests/*.py
PYTHONPATH=. python3 -m unittest discover -s tests -v
python3 tools/verify_contracts.py
python3 -m toolskim.cli serve --host 127.0.0.1 --port 8795
```

## License

Licensed under the [Apache License 2.0](LICENSE).

---

Homepage: https://www.sysruna.com · Latest Release: [v0.2.2](https://github.com/Sysruna/toolskim/releases/tag/v0.2.2)
