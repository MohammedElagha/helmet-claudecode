# Commerce / inventory / payments domain profile

Optional domain rules for projects that handle stock, orders or money. Confirm each rule against the project; they are not assumptions about it.

- Quantities: validate, never allow negative stock; changes under a transaction with row locking or atomic guarded updates.
- Money: exact decimal/integer minor units; snapshot prices on the order line; recompute totals server-side.
- Orders: explicit state machine; cancellation/refund reverses stock and ledger consistently; idempotency for create/pay/webhook endpoints.
- Payments: use the provider's hosted/tokenized flows; verify webhook signatures; never store card data; use test mode only in tests and benchmarks.
- Audit: stock, price, role and refund changes leave an activity record with actor and reason.
- Concurrency: double-submit, overselling and webhook replay are the standard failure scenarios to test.
- Treat all of the above as **High risk** in the orchestrator.
