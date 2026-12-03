# Java / JVM profile

Build tool: Maven (`pom.xml`) or Gradle (`build.gradle[.kts]`); prefer the wrapper (`./mvnw`, `./gradlew`) when present.

## Review traps
- Spring: method security and `SecurityFilterChain` rules cover every endpoint; DTOs vs entities; `@Transactional` boundaries (self-invocation does not proxy); lazy-loading N+1 (`fetch join`, entity graphs).
- JPA/SQL: native queries with concatenation; unbounded `findAll`.
- Concurrency: shared mutable state in singletons; thread-pool exhaustion on blocking calls.
- Resource handling with try-with-resources; `Optional.get()` without checks.

## Testing
JUnit via `mvn test` / `./gradlew test`; integration tests with an isolated database or Testcontainers when the project already uses them.

## Performance
JVM warm-up skews first requests: use the warm-up window and report cold vs warm separately.
