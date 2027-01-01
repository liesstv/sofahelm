# Feature 003 · Room-scoped programmatic control

A local automation operator needs a documented way to inspect and control one paired room without acquiring a browser cookie or access to other rooms.

- R1 Disabled by default. An explicit, private operator configuration grants a client read-only or control over named rooms. Missing or invalid credentials fail closed. Only paired and permitted rooms and devices are visible.
- R2 List rooms and devices, query state and capabilities, and submit supported launcher actions. No clipboard, microphone, arbitrary input, file path, URL, system power or shell tool.
- R3 Every command carries an ID, target assignment, observed revision and generation, and a short absolute expiry. Repeats return the original outcome without a new effect. Reject changed payloads with the same ID. Never enqueue offline commands.
- R4 Share authoritative state with browser clients. Never include field contents, credentials or photo bytes in responses. Provide versioned OpenAPI documentation.

Acceptance requires denied cross-room reads and writes, view-only refusal, duplicate and expired input checks, concurrent requests, content-free state and browser updates after API activity.

R5 A local agent may discover and query permitted rooms via Streamable HTTP. Control clients can request Home, Photos or Search with an explicit room, observed context and stable per-request key. A repeated request never performs a second effect. Read grants must not advertise or execute mutations. No arbitrary input tools.

R6 Distinguish controller liveness, controller readiness and paired agent availability. Health probes reveal no room names. Scope metrics to permitted rooms and emit no media metadata, command IDs, session IDs, input text or credentials. A dropped room must not make the healthy controller restart.
