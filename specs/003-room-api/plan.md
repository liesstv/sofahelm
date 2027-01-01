# Implementation plan

Use the same loopback origin and agent path as the browser. Follow [ADR 0008](../../docs/adr/0008-scoped-api.md). No new listener, production deployment or network access. Check authorization before any inventory lookup. Version contracts separately from agent wire protocol. Exercise transport faults using feature 002 tests. This slice leaves input text restricted to manually granted fields. No media commands depend on an LLM.

For R5, follow ADR 0009. Test through an independent official SDK client connected over HTTP with a private synthetic token. Check discovery, write denial, duplicate control and cross-room rejection. Keep the endpoint opt-in and machine-only.

Exercise grant-restricted Prometheus metrics before, during and after a room disconnect. Verify the loopback controller stays ready, other rooms remain usable and metric labels are fixed. No telemetry export or scrape target registration.
