# NoSQL profile

## Review traps
- Query injection through operator objects (for example `{"$ne": ...}` in user JSON); validate and cast input types.
- Schema-less drift: validate shape at write time; plan index creation and TTLs.
- Unbounded documents/lists, hot keys, missing pagination or scan operations in hot paths.
- Redis: key naming and expiry, no secrets in keys, atomicity via Lua/transactions where multiple keys change, cache invalidation correctness, persistence expectations.
- DynamoDB/Mongo: model for access patterns; consistency level for read-after-write requirements.

## Safety
Use isolated instances/namespaces for tests; never `FLUSHALL`, drop collections or run scans on shared data.
