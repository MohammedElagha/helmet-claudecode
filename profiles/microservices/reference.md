# Microservices / multi-service profile

## Review traps
- Contract changes (OpenAPI, protobuf, events) must stay backward compatible or be versioned; list consumers affected.
- Timeouts, retries with backoff and jitter, idempotency keys on retried writes, circuit breaking; no distributed transaction assumptions - use sagas/outbox where consistency matters.
- Each service owns its data; no cross-service database access.
- AuthN/Z propagated and verified at every service boundary; service-to-service credentials not shared or hardcoded.
- Observability: correlation IDs, structured logs without secrets, health/readiness endpoints.

## Working in a multi-service repo
Scope each task to the affected service(s); run each service's own test command; note cross-service impact in the brief. `helmet.json` can list per-service commands under `services`.
