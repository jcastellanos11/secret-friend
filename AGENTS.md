# Coding agent instructions

Read README.md, PLANNING.md, docs/GAME_RULES.md and docs/SCORING.md before editing. GAME_RULES governs gameplay; SCORING governs numeric rules and award eligibility. ROADMAP is context only, never implementation authorization. Explicit user decisions override these documents; document any approved change before coding it.

## Working agreement

- Implement only the requested phase. Do not proceed automatically to the next phase.
- Inspect existing files first; preserve user changes. Keep changes small and reviewable.
- Prefer a straightforward modular monolith and a simple React UI. No microservices, Kubernetes, Redis, Celery, WebSockets, complex state libraries or generic rule engines.
- Use stable identifiers and central constants; no hardcoded product branding or duplicated scoring logic.
- Use REST, typed request/response schemas, database migrations, UTC timestamps and a room IANA timezone for display/deadlines.
- Backend is authoritative for identity, authorization, state transitions, deadlines and points. Never trust a client-supplied score, sender identity, role or room membership.
- Never serialize hidden assignment information in API responses, logs, photo metadata, URLs or errors. Admins and moderators have scoped permissions, not unrestricted access.
- Use cryptographically random session/recovery credentials; hash secrets at rest, avoid logging them, use HTTPS and revoke old sessions on recovery. Invitation codes are not authentication. Rate-limit joins, recovery and writes.
- Store images privately; verify room access and publication state before issuing short-lived access URLs. Re-encode images server-side to strip metadata; validate size, decoded image format and dimensions. No arbitrary SVG or executable uploads. Do not expose service credentials to the frontend.
- Use database constraints and transactions for joining, starting, sequential missions and idempotent score events. Test race conditions where practical.
- Keep UI mobile-first and accessible, with EN/ES/TR strings and locale-independent identifiers. Never translate user-written content automatically.
- Development seed/demo controls must be inaccessible in production. Use injectable clocks in tests, not a public time-travel endpoint.
- Implement safe, retryable deadline settlement. Expiration must work even when no users are online; use a minimal scheduled cleanup/settlement job if hosting supports it, plus on-request catch-up. No unnecessary queue infrastructure.
- Do not deploy or provision paid resources without user approval. Do not commit unless asked. Never claim a test or deployment succeeded without evidence.

## Deliverables after every phase

Report changed files, commands actually run, test results, manual verification steps, remaining limitations and any decisions requiring review. Update README and PLANNING status only to reflect verified results. Stop after the requested phase.

## Defaults versus confirmed rules

The specification explicitly marks proposed implementation defaults. They may be used to keep development moving, but must be reported and remain easy to change. Never silently invent new gameplay. If a material conflict is found, implement the unaffected work and flag the conflict.
