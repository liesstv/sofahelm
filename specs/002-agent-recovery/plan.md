# Plan

Apply [ADR 0007](../../docs/adr/0007-agent-recovery.md). Use the existing reducer in a child process. A private pipe supplies the loopback endpoint, temporary trust anchor and room credential. A controller-assigned generation and correlated acknowledgment replace the ad hoc request-response pair. Keep the single-process mode for deterministic unit tests. Frontend invalidations use the existing stream. Synthetic tests before release cover all four requirements.

Local control stays in the agent reducer. No credentials or typed text in snapshots, durable state or logs. All tests use isolated synthetic rooms. Production provisioning, persistent identities, LAN exposure, remote execution and physical display access are out of scope.
