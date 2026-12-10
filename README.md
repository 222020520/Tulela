# TULELA
### The Next Generation Personal AI Operating System

**An ambitious JARVIS-inspired artificial intelligence assistant.**

TULELA is a project to build an advanced personal AI assistant inspired by the fictional JARVIS system from Iron Man.

The vision is to develop a complete AI operating environment capable of understanding natural language, reasoning, remembering context, interacting with software, managing workflows, and coordinating connected devices and services.

TULELA is intended to go beyond a conventional chatbot. Its long-term goal is to become an intelligent digital companion and personal operating system.

---

## Project Vision

Build a real-world JARVIS-inspired infrastructure with:

- Natural conversational intelligence.
- Persistent memory and contextual awareness.
- Voice recognition and voice responses.
- Autonomous task execution with user authorization.
- Computer and operating-system interaction.
- Application and service integration.
- Real-time information processing.
- Personal and professional workflow management.
- Extensible AI agent architecture.

## Core System Architecture

The planned TULELA infrastructure is organized into the following systems:

### 1. TULELA Core
The central intelligence and orchestration layer.

Responsibilities:
- Process user requests.
- Coordinate specialized AI agents.
- Manage system operations.
- Route tasks to appropriate modules.
- Maintain application state.

### 2. Intelligence Engine
The reasoning and language-processing system.

Planned capabilities:
- Natural language understanding.
- Contextual reasoning.
- Multi-step problem solving.
- AI model integration.
- Decision support.
- Task planning.

### 3. Memory Infrastructure
A persistent knowledge and context system.

Planned capabilities:
- Short-term conversational memory.
- Long-term memory.
- User preferences.
- Historical context retrieval.
- Knowledge organization.
- Memory management.

### 4. Voice Interface
The human-to-AI communication layer.

Planned capabilities:
- Speech-to-text.
- Text-to-speech.
- Voice activation.
- Conversational voice interaction.
- Configurable assistant voice.

### 5. Autonomous Agent System
A collection of specialized agents coordinated by TULELA Core.

Potential agents:
- Research Agent.
- Development Agent.
- Computer Automation Agent.
- Personal Assistant Agent.
- Data Analysis Agent.
- Security Monitoring Agent.
- System Administration Agent.

### 6. Computer Interaction Infrastructure
The system responsible for interacting with computers and applications.

Planned capabilities:
- Application launching.
- File and folder management.
- Command execution.
- Browser automation.
- Desktop interaction.
- System monitoring.

All sensitive operations should require appropriate permissions and safeguards.

### 7. Integration Infrastructure
A modular integration layer for connecting external services, APIs, applications, and devices.

### 8. Security Infrastructure
Security is a foundational requirement.

Planned capabilities:
- Authentication.
- Role-based permissions.
- Secure credential management.
- Action approval controls.
- Audit logging.
- Data protection.

---

## Device and installation direction

TULELA is designed for **Option C: a Windows host with an independent Android client**.

- **Windows:** the main installation runs TULELA Core locally and provides the full host capabilities when the computer is on.
- **Android:** a separate mobile installation keeps basic features such as notes, tasks, saved items and settings available when Windows is off.
- **Connected mode:** when paired and connected, Android can access explicitly authorized Windows-hosted capabilities.
- **Security:** initial pairing is intended for the same trusted local network, with a short-lived code, confirmation on Windows, revocable device credentials and encrypted authenticated transport.
- **Offline behavior:** mobile data remains on the phone until synchronization is confirmed. Conflicts must not be silently overwritten.

The Windows installer and Android application are **not available yet**. This section records the accepted architecture, not a claim that installable builds already exist. See [ADR-002](docs/ADR-002-windows-host-android-client.md).

## Development Roadmap

| Phase | Objective |
|---|---|
| 1 | Core assistant infrastructure |
| 2 | Local inference and model integration |
| 3 | Persistent memory and user controls |
| 4 | Voice recognition and responses |
| 5 | Autonomous agent coordination and permissions |
| 6 | Computer and desktop interaction |
| 7 | Windows desktop client and installer |
| 8 | Android offline client and secure pairing |
| 9 | Synchronization, external integrations and advanced automation |

These phases describe the intended development direction, not a claim that the features are already implemented.

## Design Philosophy

TULELA is being envisioned around five principles:

1. **Intelligence:** Understand requests rather than simply respond to keywords.
2. **Awareness:** Maintain relevant context across interactions.
3. **Autonomy:** Execute approved tasks with minimal unnecessary intervention.
4. **Extensibility:** Support new models, agents, tools, and integrations.
5. **Security:** Keep the user in control of sensitive operations.

## Project Status

<escape>🚧</escape> **Under Development**

TULELA is an evolving AI infrastructure project. Its architecture and capabilities will expand as development progresses.

## Long-Term Goal

The ultimate objective is to create a sophisticated personal AI operating system that brings together intelligence, memory, communication, automation, and computer interaction under one unified assistant.

**Not just another chatbot. A complete intelligent assistant infrastructure.**

---

*Project: TULELA*  
*Category: Artificial Intelligence / Autonomous Agents / Personal AI Infrastructure*  
*Inspiration: JARVIS (Iron Man)*

## Sensitive tool approvals

TULELA does not accept a caller-supplied `approved: true` flag. A tool marked as requiring approval must be submitted as an approval request, reviewed, approved with the separately configured `TULELA_APPROVAL_KEY`, and then executed using its one-time request ID.

Set a long, random local secret in `.env`:

```dotenv
TULELA_APPROVAL_KEY=replace-with-a-long-random-secret
```

Approval requests are stored in `.tulela/approvals.sqlite3`, expire after 10 minutes, and can be consumed only once. Expired requests are permanently marked expired and cannot be executed; the approval lifecycle is covered by automated tests. The approval credential is sent in the `X-TULELA-APPROVAL-KEY` header to the approve or reject endpoint. Keep the API bound to `127.0.0.1`; this is a local development approval gate, not a complete multi-user identity or production authorization system. Do not expose the API to a network until authentication, transport security, and request-review UI are implemented.

API flow:

1. `POST /api/v1/tools/requests` with `tool_name` and `arguments`.
2. `POST /api/v1/tools/requests/{request_id}/approve` with the approval header, or use `/reject`.
3. `POST /api/v1/tools/execute` with `tool_name` and `approval_request_id`.

## Local identity foundation

The first identity layer stores local user accounts in `.tulela/users.sqlite3`. Passwords are salted and hashed with the Python standard-library scrypt implementation; plaintext passwords and password hashes are never returned by the public user-store methods. Usernames are normalized and unique, and passwords must be 12-256 characters.

This stage provides the storage and credential-verification foundation only. It does not yet expose registration or login routes, issue sessions, or provide multi-user authorization. Those capabilities will be added in separate tested stages before any network exposure.

## Local login sessions

The local identity layer now supports credential verification and opaque bearer sessions. Use `POST /api/v1/auth/login` with a username and password to receive a session token, `GET /api/v1/auth/me` with an `Authorization: Bearer <token>` header to resolve the current account, and `POST /api/v1/auth/logout` with the same header to revoke that session.

Session tokens are generated with a cryptographically secure random source. Only SHA-256 token digests are persisted in `.tulela/sessions.sqlite3`; the raw token is returned once at login. Sessions expire after 12 hours by default and can be configured with `TULELA_SESSION_TTL_SECONDS` (60 seconds to 30 days). The database path is configurable with `TULELA_SESSION_DB_PATH`.

This is the session foundation, not yet a complete authorization boundary: existing application endpoints are not all protected by login checks in this stage. Do not expose TULELA beyond the local machine until route-level authorization, account provisioning, role permissions, and transport security are completed. Account creation remains an explicit local setup operation; there is no public self-registration endpoint.


## Windows–Android device pairing foundation

The host-side pairing API uses authenticated Windows user sessions and a short-lived, single-use pairing code. A mobile client claims the code, Windows explicitly approves the pending device, and the mobile client redeems its private polling secret for a device bearer token. The host can list devices and revoke them; revocation invalidates the token.

- Pairing codes expire after five minutes by default and are single-use.
- Pending pairing requests expire no later than ten minutes after claim.
- Pairing secrets and device bearer tokens are stored only as SHA-256 digests.
- The device bearer token is returned once, only after Windows approval.
- Device listing never returns credentials.
- Device credentials are separate from user login sessions.
- Pairing does not grant access to Windows tools; route-level device permissions are a later security milestone.

The pairing database is .tulela/devices.sqlite3 and can be configured with TULELA_DEVICE_DB_PATH. Pairing is an API foundation only: no Android UI, QR scanner, encrypted LAN listener, sync engine, or installable app has shipped yet. Keep the host bound to 127.0.0.1; do not expose it to a network until TLS and a reviewed LAN transport are implemented.

API sequence:

1. Windows signs in and calls POST /api/v1/devices/pairing-codes.
2. Android calls POST /api/v1/devices/pairing-requests with the code and device details.
3. Windows reviews GET /api/v1/devices and approves with POST /api/v1/devices/pairing-requests/{request_id}/approve.
4. Android redeems with POST /api/v1/devices/pairing-requests/{request_id}/redeem and its poll_secret.
5. Android validates its credential with GET /api/v1/devices/me; Windows revokes access with DELETE /api/v1/devices/{device_id}.


## Secure Windows–Android LAN transport

TULELA remains loopback-only by default. Remote binding is rejected unless both a TLS certificate and private key are configured. Generate a self-signed host identity on Windows after installing TULELA:

    python -m pip install -e .
    tulela-cert --host 192.168.1.25

Replace the example address with the Windows computer's current LAN IP. The command writes the certificate and private key under .tulela/tls and prints the certificate SHA-256 fingerprint. Keep the private key on Windows; only the fingerprint/certificate may be shared with the Android client. The Android client must pin the exact fingerprint rather than disabling certificate validation.

For LAN mode, configure .env with:

    TULELA_HOST=0.0.0.0
    TULELA_PORT=8765
    TULELA_TLS_CERTFILE=.tulela/tls/host.crt
    TULELA_TLS_KEYFILE=.tulela/tls/host.key

Then start TULELA with `python -m tulela.main`. The API is served over HTTPS. If the certificate or key is missing, startup fails closed. The default local-only mode needs no certificate.

**LAN safety boundary:** until device-scoped authorization is implemented for every application route, remote clients are restricted to health, pairing claim/redeem, and their own device credential validation. The Windows loopback interface retains the full local API. Android does not yet receive access to memory, tools, or synchronization endpoints. Do not configure router port forwarding or expose TULELA to the public internet.

The self-signed certificate expires after 397 days. If it is replaced, Android must verify and approve the new fingerprint before reconnecting. A changed fingerprint must never be silently trusted.


## Fixing Ruff errors on Windows

From the repository root in PowerShell, install the development tools once:

    python -m pip install -e ".[dev]"

Whenever Ruff reports errors, run the single repair command:

    .\scripts\fix.ps1

It automatically fixes supported lint issues (including import order), formats the Python files, runs the remaining lint checks, and executes the test suite. Any remaining non-automatic issue is reported rather than silently ignored.

To run checks without changing files:

    .\scripts\check.ps1

GitHub Actions runs the same Ruff lint and formatting checks in verification mode. The CI pipeline does not rewrite files automatically; the repair script is the local fix step.
