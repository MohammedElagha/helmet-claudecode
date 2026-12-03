---
name: helmet-security-review
description: Stack-neutral application-security checklist based on OWASP categories - authn/authz, injection, XSS, secrets and sensitive data, mass assignment, business-logic abuse, race conditions, dependencies. Preloaded by helmet-security-reviewer; usable directly on a diff.
user-invocable: true
argument-hint: "[files or diff range]"
---

# Security review checklist

Review changed code and its entry points. Authorization decisions must be server-side. Never reproduce secret values in output.

1. **Authentication** - password hashing with a modern adaptive algorithm; session/token lifetime, rotation and invalidation; rate limiting and lockout on credential endpoints; no credentials in URLs or logs.
2. **Authorization / IDOR** - every route/handler checks the actor's right to the **specific object**, not only role; list endpoints filter by ownership/tenant; admin-only operations enforced on the server; default deny.
3. **Injection** - parameterized queries only; no string-built SQL/NoSQL/OS/LDAP commands; safe deserialization; path inputs normalized and confined; SSRF protection on user-supplied URLs.
4. **Output encoding / XSS** - context-aware escaping; no raw HTML from untrusted data; CSP and cookie flags (HttpOnly, Secure, SameSite) where applicable; CSRF protection for cookie-authenticated state changes.
5. **Mass assignment / overposting** - explicit allowlists of writable fields; privileged fields (role, price, owner, status) not client-settable.
6. **Secrets and sensitive data** - no secrets in code, config committed to VCS, logs or errors; encryption in transit; PII minimized, masked in logs, retained deliberately.
7. **Business-logic abuse** - client-supplied prices/quantities/discounts re-validated; replay and double-submit protection (idempotency keys); state machines enforce legal transitions; race conditions (check-then-act) guarded by transactions/locks/unique constraints.
8. **Dependencies and config** - new packages justified and maintained; debug modes off by default; permissive CORS or wildcard hosts flagged; file upload type/size/storage location validated.

Output each finding with file:line, attack scenario, impact, severity (Critical/High/Medium/Low), minimal fix. Unconfirmed items are "Potential".
