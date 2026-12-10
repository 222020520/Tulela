# ADR-002: Windows host and independent Android client

- Status: Accepted
- Date: 2026-12-10
- Decision owners: TULELA project

## Context

TULELA must be installable and useful on both the user's Windows computer and Android phone. The Windows computer is the primary host for the full local-first assistant, but the phone must retain useful basic functionality when the computer is shut down or unreachable.

The target Windows development machine is resource-constrained. The core and client must therefore remain lightweight, and local model inference must be an optional capability selected only after hardware checks.

## Decision

Adopt a **Windows host + independent Android client** architecture (Option C).

### Windows host

The Windows installation will run the authoritative TULELA Core as a local service or background process. It will own:

- Local inference runtime adapters and model availability.
- Primary tool registry, permission checks, approval workflow and audit trail.
- Primary account and device-pairing authority.
- Host-side memory and application integrations.
- A loopback-only API by default.

The Windows desktop interface will be a client of the local core, not a second implementation of business logic.

### Android client

The Android installation will provide a standalone mobile experience for basic functions when Windows is offline. Initial offline-capable features should include local notes, tasks, saved items and settings. Mobile data must remain available on the phone without a Windows connection.

When paired and connected, Android may access explicitly authorized host capabilities through a versioned device API. The phone must clearly distinguish local/offline data from host data and show connection/sync state.

The Android client must not silently gain permission to execute Windows tools. Sensitive host actions remain subject to host-side authorization, approval and audit logging.

### Pairing and transport

- Start with explicit pairing on the same trusted local network.
- Pairing must use a short-lived, single-use code and an explicit confirmation on the Windows host.
- Issue a revocable device credential after successful pairing; never store the pairing code as a long-term credential.
- Require authenticated encrypted transport for device sessions.
- Support device listing and revocation from the Windows host.
- Do not instruct users to expose the API with router port forwarding.
- Remote access beyond the local network is a later milestone and must use a secure tunnel or relay design, not an unauthenticated public API.

### Data ownership and synchronization

- Windows remains authoritative for host-side memory, tools, approvals and audit records.
- Android remains authoritative for mobile-only data created while offline until synchronization is acknowledged.
- Define versioned sync records with stable IDs, timestamps and deletion markers before implementing sync.
- Do not overwrite conflicting records silently. Surface conflicts or use a documented deterministic merge policy per data type.
- Do not sync passwords, session tokens, approval secrets or other credentials as user data.
- Provide a user-visible last-sync time and pending-sync indicator.

## Consequences

- The phone remains useful when the PC is off, but full Windows-hosted capabilities are unavailable until it reconnects.
- Full assistant inference on Android is not part of the first mobile milestone. It can be evaluated separately against actual phone hardware.
- Windows and Android share API contracts and data models, not a requirement to run identical binaries.
- The first release can ship with lightweight core functionality before local model inference is installed.
- Packaging, signing, upgrades, backup/restore and recovery must be designed before production distribution.

## Delivery sequence

1. Define device, pairing and sync API contracts with tests.
2. Add host-side device registration, revocation and authorization.
3. Add a lightweight Windows launcher/service and local desktop client.
4. Add Android offline storage and basic screens.
5. Add paired connection and conflict-safe synchronization.
6. Add signed Windows installer and Android distribution builds.
7. Add optional secure remote connectivity and evaluate mobile inference separately.

## Explicit non-goals for the first release

- No public unauthenticated API.
- No automatic port forwarding.
- No requirement for a hosted AI provider.
- No promise of full AI inference on the current low-memory Windows computer or on an untested Android device.
- No claim that installers or mobile binaries exist until release artifacts are built and tested.
