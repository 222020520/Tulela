# TULELA Architecture

## Architectural rules
- Keep the core independent of any single AI model vendor.
- Local-first intelligence is the default. Core assistant operation must not require OpenAI, another hosted model provider, API credits, or vendor credentials.
- Put inference runtimes and external capabilities behind explicit interfaces and adapters.
- TULELA owns orchestration, memory, planning, tool execution, permissions, and auditability; the model is an inference component, not the operating system.
- Keep API transport separate from orchestration and domain logic.
- Treat memory, tools, voice, and integrations as modules—not hidden side effects.
- Require authorization and auditable approval before sensitive computer or account actions.
- Never commit credentials, tokens, model weights, personal data, or local runtime state.

## Device architecture: Windows host + Android client

TULELA follows Option C: the Windows computer hosts the full local-first core, while Android remains useful independently for basic mobile functions.

- **Windows host:** authoritative TULELA Core, local model adapters, host tools, permissions, approvals, audit trail, primary memory and device-pairing authority.
- **Android client:** offline-capable notes, tasks, saved items and settings; connects to the Windows host for explicitly authorized capabilities when it is available.
- **Shared contracts:** versioned API and synchronization schemas. The clients do not duplicate core business logic.
- **Pairing:** explicit same-network pairing with a short-lived single-use code, user confirmation, revocable device credentials and HTTPS using a pinned host-certificate fingerprint.
- **LAN exposure:** loopback-only by default; remote binding requires both TLS files. Until all routes have device-scoped authorization, remote clients are allowlisted to pairing and device-self-validation endpoints only.
- **Security:** loopback-only host API by default. No public port forwarding. Sensitive Windows actions remain authorized and audited by the host.
- **Synchronization:** stable record IDs, timestamps and deletion markers; no silent conflict overwrites; visible connection and sync status. Credentials and approval secrets are never synchronized as user data.

The detailed decision and delivery sequence are in [ADR-002](ADR-002-windows-host-android-client.md).

## Intelligence deployment

- Primary direction: self-hosted local inference through a llama.cpp server adapter.
- Optional future runtime: vLLM for suitable high-throughput GPU/Linux deployments.
- Optional future runtime: Ollama as a local runtime adapter, not a required service.
- Hosted providers are opt-in extensions only and cannot be required for normal operation.
- Model selection and quantization must be based on measured target hardware; do not assume a model will fit in RAM or VRAM.
- After model and runtime installation, core inference should be capable of running offline.
- Android full-model inference is a separate, hardware-dependent future evaluation; the initial Android client focuses on offline utility and secure access to the Windows host.

See [ADR-001](ADR-001-independent-local-first-intelligence.md) for the accepted decision.

## Initial repository layout

- src/tulela/api/: HTTP interface and application factory
- src/tulela/core/: request orchestration and domain services
- src/tulela/providers/: pluggable model-provider contracts and adapters
- src/tulela/config.py: typed environment configuration
- src/tulela/schemas.py: API contracts
- src/tulela/main.py: local server entry point
- tests/: automated tests
- docs/: architecture and engineering decisions

Future client and packaging areas will be introduced as their implementations are selected and tested; they are not present yet.

## Build sequence

1. Core API and provider contract (implemented foundation).
2. Local inference adapter, model/runtime health checks, and safe prompt/context assembly.
3. Persistent conversation and user memory with explicit controls.
4. Voice input/output adapters.
5. Agent registry, task plans, tool permissions, and approval gates.
6. Sandboxed computer interaction.
7. External integrations and device adapters.
8. Device pairing, TLS transport, remote route restrictions and device-scoped authorization.
9. Conflict-safe synchronization with explicit offline behavior.
10. Lightweight Windows desktop client, launcher/service and installer.
11. Android offline client, pinned-certificate connection and distribution build.
12. Security hardening, observability, backup/restore and release automation.

## Initial API

- GET /health — process health check.
- POST /api/v1/assistant/message — provider-neutral assistant message endpoint.

The message endpoint deliberately returns HTTP 503 until a real local model provider is configured. It does not pretend to be an intelligent assistant before an actual model integration exists.

## Local development

Requires Python 3.11 or newer.

Create a virtual environment, install the development dependencies, run pytest, then start the server:

    python -m venv .venv
    .venv\\Scripts\\Activate.ps1
    python -m pip install -e ".[dev]"
    python -m pytest
    python -m tulela.main

Open http://127.0.0.1:8765/docs for interactive API documentation.
