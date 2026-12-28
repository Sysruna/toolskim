# AGENTS.md — Sysruna/toolskim

Machine-readable guide for AI coding & integration agents working with `Sysruna/toolskim` (`v0.2.2`, Apache-2.0, interfaces: `http, mcp`).

## Discovery & Surface
- `manifest/sysruna-service.json` — Machine-readable service manifest (`contracts_version: 0.2.2`, layer: `discovery`)
- `llms.txt` — LLM/agent discovery index
- `GET /health` — Liveness probe
- `POST /mcp` — Stateless MCP `2026-07-28` (`tools/list`: toolskim_retrieve, toolskim_expand_schema, toolskim_verify_pin, toolskim_slice_context, toolskim_status)
- Ecosystem Onboarding: `GET /v1/onboarding/capabilities` (`Sysruna/ereon`) · `GET /api/onboarding/capabilities` (`Sysruna/syncdok`)

## Hard Rules
- **Immutable Contracts**: Never modify `schemas/contracts/*` or `contracts.lock.json` (`0.2.2`).
- **ToS Compliance**: Tier 0 (`browser-cookie`, `session-scrape`, `oauth-proxy`) is strictly prohibited across all Sysruna modules.
- **Zero-Secret Hygiene**: Never commit tokens, private IPs, or local credentials.
- **Fail-Closed & DCO**: Default to safe denial on unknown inputs; commit with `git commit -s` (`Signed-off-by:`).

## Local Verification
```bash
python3 tools/verify_contracts.py
python3 -m unittest discover -s tests -v
```
