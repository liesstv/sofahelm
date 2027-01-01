# Implementation plan

Use the same loopback origin and agent path as the browser. Follow [ADR 0008](../../docs/adr/0008-scoped-api.md). No new listener, production deployment or network access. Check authorization before any inventory lookup. Version contracts separately from agent wire protocol. Exercise transport faults using feature 002 tests. This slice leaves input text restricted to manually granted fields. No media commands depend on an LLM.
