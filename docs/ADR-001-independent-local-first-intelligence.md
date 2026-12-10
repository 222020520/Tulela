# ADR-001: Independent, Local-First Intelligence

- Status: Accepted
- Date: 2026-12-10

## Context

TULELA must not depend on OpenAI or any other hosted AI vendor to provide its core intelligence. The system must remain usable without vendor API keys, subscription quotas, hosted inference credits, or third-party account availability.

## Decision

1. TULELA owns its orchestration, memory, planning, tool execution, permissions, and user interface.
2. The default intelligence deployment is local-first: model inference runs on hardware controlled by the operator.
3. The first inference adapter will target a self-hosted llama.cpp server. TULELA will communicate through a small internal provider interface and a documented local HTTP endpoint. No OpenAI SDK, API key, or hosted OpenAI service is required.
4. vLLM may be added later as an optional high-throughput runtime for suitable GPU/Linux deployments. It is not required for the first release.
5. Ollama may be supported later as an optional local runtime, but it will not be the core architecture or a mandatory dependency.
6. Hosted model providers, if ever added, must be opt-in adapters and must never be required for startup or normal operation.
7. Model files, inference endpoints, and hardware-specific settings are configuration, not hard-coded assumptions.

## Consequences

- TULELA can operate offline after its runtime and model files are installed.
- Privacy and operating costs are controlled locally, subject to the selected model license and hardware.
- Response quality and speed depend on the chosen open-weight model and available CPU, RAM, and GPU.
- We must detect missing runtimes/models and report actionable status rather than pretending inference is available.
- We must select a model size and quantization only after the target machine's CPU, RAM, GPU, and VRAM are known.

## Initial implementation sequence

1. Keep the existing provider-neutral interface.
2. Add a llama.cpp HTTP adapter using the local server endpoint.
3. Add model/runtime health checks and clear unavailable-state reporting.
4. Add tests with a mocked local endpoint; tests must not download models.
5. Add model installation and launch instructions only after confirming the target hardware.
