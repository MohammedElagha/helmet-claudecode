# Relational database profile

## Review traps
- Parameterized queries only. Migrations: reversible or deliberately forward-only; avoid long table locks (add nullable column then backfill; create indexes concurrently where the engine supports it).
- Constraints (NOT NULL, UNIQUE, FK, CHECK) mirror business rules; money in exact decimal types.
- Indexes for new filters/joins/sorts; check `EXPLAIN` on realistic data; avoid `SELECT *` on wide tables in hot paths.
- Transactions and isolation: read-modify-write needs row locks (`SELECT ... FOR UPDATE`), atomic updates (`SET qty = qty - ?` with a guard), or unique constraints.
- Engine differences: SQLite does not enforce row locks like MySQL/PostgreSQL; say what a test cannot prove.

## Safety
Never run destructive SQL or migrations against shared data without explicit approval. Use an isolated database for tests and performance runs.
