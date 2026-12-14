---
paths:
  - "**/auth/**"
  - "**/*permission*"
  - "**/middleware/**"
---
# Security baseline (loads for auth/permission files)

- Enforce authorization server-side on every route and object access; never trust client-supplied roles or ids.
- Validate and encode all external input; no secrets in code, logs or errors.
- Any change here is at least HIGH risk: security review plus functional tests are required.
