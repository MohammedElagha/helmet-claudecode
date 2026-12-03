# .NET / C# profile

## Review traps
- ASP.NET Core: `[Authorize]`/policies on every endpoint, global fallback policy, model binding over-posting (use DTOs), antiforgery for cookie auth.
- EF Core: tracking vs `AsNoTracking`, N+1 via lazy loading or missing `Include`, raw SQL (`FromSqlRaw`) with interpolation, migrations reviewed before apply.
- `async` all the way: no `.Result`/`.Wait()`; `CancellationToken` propagated; `HttpClient` via `IHttpClientFactory`.
- Secrets in `appsettings*.json` instead of user-secrets/environment/secret store.

## Testing
`dotnet test` (xUnit/NUnit/MSTest as the project uses). Use `WebApplicationFactory` with an isolated database for integration tests.
