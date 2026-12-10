# TULELA Architecture

## Architectural rules
- Keep the core independent of any single AI model vendor.
- Put external capabilities behind explicit interfaces and adapters.
- Keep API transport separate from orchestration and domain logic.
- Treat memory, tools, voice, and integrations as modules—not hidden side effects.
- Require authorization and auditable approval before sensitive computer or account actions.
- Never commit credentials, tokens, personal data, or local runtime state.

## Initial repository layout
- src/tulela/api/: HTTP interface and application factory
- src/tulela/core/: request orchestration
- src/tulela/providers/: pluggable model-provider contracts and adapters
- src/tulela/config.py: typed environment configuration
- src/tulela/schemas.py: API contracts
- src/tulela/main.py: local server entry point
- tests/: automated tests
- docs/: architecture and engineering decisions

## Build sequence
1. Core API and provider contract (current foundation).
2. Model adapters and safe prompt/context assembly.
3. Persistent conversation and user memory with explicit controls.
4. Voice input/output adapters.
5. Agent registry, task plans, tool permissions, and approval gates.
6. Sandboxed computer interaction.
7. External integrations and device adapters.
8. Security hardening, observability, packaging, and release automation.

## Initial API
- GET /health — process health check.
- POST /api/v1/assistant/message — provider-neutral assistant message endpoint.

The message endpoint deliberately returns HTTP 503 until a real model provider is configured. It does not pretend to be an intelligent assistant before an actual model integration exists.

## Local development
Requires Python 3.11 or newer.

Create a virtual environment, install the development dependencies, run pytest, then start the server:

    python -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    python -m pytest
    python -m tulela.main

Open http://127.0.0.1:8765/docs for interactive API documentation.
