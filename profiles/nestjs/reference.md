# NestJS profile

## Where things usually live
Modules, controllers, providers (services), guards, pipes, interceptors, DTOs under `src/`; e2e tests under `test/`.

## Review traps
- Every controller route needs the right guard (`@UseGuards`) or a documented public decorator; check global guards in `main.ts`/`AppModule`.
- DTOs validated with `ValidationPipe` (`whitelist: true`, `forbidNonWhitelisted` where appropriate); entities never returned directly when they hold private fields.
- Circular module/provider dependencies; request-scoped providers on hot paths hurt performance.
- ORM transactions: confirm the transaction manager is actually passed to repositories.

## Testing
Unit tests with `Test.createTestingModule` and mocked providers; e2e with `supertest` against an isolated database.
