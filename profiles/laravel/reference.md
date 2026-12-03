# Laravel profile

Advice for typical Laravel projects. Verify against the project's code and `composer.json` first.

## Where things usually live
Routes `routes/`, controllers `app/Http/Controllers`, form requests `app/Http/Requests`, models `app/Models`, policies `app/Policies`, migrations `database/migrations`, factories `database/factories`, tests `tests/Feature` and `tests/Unit`.

## Review traps
- N+1: use `with()` / `load()`; check list views and API resources.
- Mass assignment: `$fillable` / `$guarded`; avoid `Model::unguard()` and `$request->all()` into `create`.
- Authorization: policies/gates or middleware on every route; do not rely on hidden UI.
- Stock/money changes: `DB::transaction` plus `lockForUpdate()` on the contended rows; exact decimal columns, not floats.
- Validation in Form Requests; escaped Blade output (`{{ }}`), review every `{!! !!}`.
- Migrations: avoid editing shipped migrations; add new ones.

## Testing
`php artisan test` (or `vendor/bin/pest`). Use `RefreshDatabase` against a dedicated test database; never the development database. SQLite in-memory does not exercise row locking - state this as a limit.

## Performance adapter (optional)
`perf/db-stats.php` and `perf/profile-request.php` boot the app and report queries, duplicates and timing for a request. They refuse to run unless `PERF_ISOLATED=1` is set (or `PERF_ALLOW_REMOTE_DB=1` for an explicitly authorized remote database). Point them at an isolated database. Configure the user with `PERF_USER_EMAIL`.
