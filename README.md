<p align="center">
  <img src="./assets/banner.svg" alt="toolskim — Hybrid Tool RAG & Schema-Pin Guard" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/Sysruna/toolskim/actions/workflows/ci.yml"><img src="https://github.com/Sysruna/toolskim/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/Sysruna/toolskim/releases/tag/v0.2.2"><img src="https://img.shields.io/badge/Release-v0.2.2-6366f1?style=flat-square" alt="Release v0.2.2" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-3b82f6?style=flat-square" alt="Apache-2.0" /></a>
  <a href="./llms.txt"><img src="https://img.shields.io/badge/AI%20Index-llms.txt-22d3ee?style=flat-square" alt="llms.txt" /></a>
  <a href="https://www.sysruna.com/oss/toolskim"><img src="https://img.shields.io/badge/Portal-sysruna.com%2Foss%2Ftoolskim-0ea5e9?style=flat-square" alt="Portal" /></a>
</p>

# toolskim

[Korean (`README.ko.md`)](./README.ko.md) · [Agent Spec (`llms.txt`)](./llms.txt) · [Full Context (`llms-full.txt`)](./llms-full.txt) · [Showcase](https://www.sysruna.com/oss/toolskim)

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

---

<!-- sysruna-ecosystem-v022 -->
## Sysruna Agent-Native Control Plane (31 Modular Repositories)

Every module in the **[Sysruna](https://github.com/Sysruna)** ecosystem is **100% standalone**, vendor-neutral, licensed under **Apache-2.0**, and shares **byte-pinned `v0.2.2` Draft 2020-12 JSON Schema contracts**, **RFC 9457 Problem Details**, and **stateless MCP `2026-07-28`**. Compose any subset independently or orchestrate **29 registered downstream services** behind [`Sysruna/ereon`](https://github.com/Sysruna/ereon) (`factscan` incubates Stage-1 inside `siftdex`).

- **Identity & Secrets**: [`ufq-id`](https://github.com/Sysruna/ufq-id) · [`safedok`](https://github.com/Sysruna/safedok) · [`sigpass`](https://github.com/Sysruna/sigpass)
- **Governance, Evaluation, Grants & Discovery**: [`rolemd`](https://github.com/Sysruna/rolemd) · [`vestmd`](https://github.com/Sysruna/vestmd) · [`agentapis`](https://github.com/Sysruna/agentapis) · [`toolskim`](https://github.com/Sysruna/toolskim) · [`gorigate`](https://github.com/Sysruna/gorigate) · [`spanproof`](https://github.com/Sysruna/spanproof) · [`seednow`](https://github.com/Sysruna/seednow) · [`factscan`](https://github.com/Sysruna/factscan)
- **Memory, Kinship & Routing**: [`memseal`](https://github.com/Sysruna/memseal) · [`wayve`](https://github.com/Sysruna/wayve) · [`fromfive`](https://github.com/Sysruna/fromfive) · [`folkdex`](https://github.com/Sysruna/folkdex)
- **Execution, Browser, Voice, KVM, Spatial & Alerts**: [`kaged`](https://github.com/Sysruna/kaged) · [`leowser`](https://github.com/Sysruna/leowser) · [`clearsip`](https://github.com/Sysruna/clearsip) · [`knokup`](https://github.com/Sysruna/knokup) · [`brefin`](https://github.com/Sysruna/brefin) · [`cellvane`](https://github.com/Sysruna/cellvane) · [`siftdex`](https://github.com/Sysruna/siftdex) · [`keyhelm`](https://github.com/Sysruna/keyhelm) · [`tiltmo`](https://github.com/Sysruna/tiltmo)
- **Orchestration, Stage, Intents, Intake & Settlement**: [`ereon`](https://github.com/Sysruna/ereon) · [`syncdok`](https://github.com/Sysruna/syncdok) · [`relaypad`](https://github.com/Sysruna/relaypad) · [`vroker`](https://github.com/Sysruna/vroker) · [`mimeroom`](https://github.com/Sysruna/mimeroom) · [`podtap`](https://github.com/Sysruna/podtap) · [`askbay`](https://github.com/Sysruna/askbay)

Indexes: [Portal (`www.sysruna.com/oss`)](https://www.sysruna.com/oss) · [Org Profile](https://github.com/Sysruna) · [OSS Benchmarks](https://github.com/Sysruna/.github/blob/main/docs/OSS_BENCHMARKS.md) · [`llms.txt`](https://www.sysruna.com/llms.txt) · [`llms-full.txt`](https://www.sysruna.com/llms-full.txt)
<!-- /sysruna-ecosystem-v022 -->
