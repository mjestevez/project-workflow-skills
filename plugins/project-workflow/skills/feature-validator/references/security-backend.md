# Backend Security Checks

Apply on top of the common checks in `security-checklist.md` when the feature touches server code: APIs, server actions, jobs, queues, webhooks, database or infrastructure config. Reference: OWASP API Security Top 10 and ASVS. Check only the sections the feature touches.

## 1. Authorization At Every Endpoint

- Every new or changed endpoint, resolver, job trigger or message handler states whether it is public; non-public ones enforce authentication before any side effect.
- **Object-level authorization**: access to a resource checks that the caller owns it or has a role over it (no IDOR by changing an id).
- **Function-level authorization**: admin or privileged operations check the role on the server.
- **Property-level authorization**: the caller cannot read internal fields or write fields they should not (no mass assignment; explicit DTOs for input and output).
- Negative tests cover missing auth, wrong role and someone else's resource.

## 2. Input Validation And Injection

- Request bodies, params, headers and messages are validated against a schema at the boundary (types, lengths, enums, ranges).
- Database access uses parameterized queries or the ORM's safe APIs; no string-built SQL, NoSQL operators from user input or dynamic ordering without an allowlist.
- No command execution, template rendering, XML parsing or deserialization of untrusted data without safe configuration.
- File paths built from input cannot traverse outside allowed directories.

## 3. Outbound Requests And SSRF

- Outbound URLs come from configuration or an allowlist; user-supplied URLs are validated (scheme, host, no internal addresses or metadata endpoints) before fetching.
- Timeouts, retries and response sizes are bounded.
- Credentials for third-party services stay server-side and are scoped to the minimum permissions.

## 4. Webhooks And Integrations

- Incoming webhooks verify signatures or shared secrets and reject replays (timestamp or idempotency key).
- Processing is idempotent; duplicated deliveries do not duplicate side effects.
- Responses from third parties are validated before use.

## 5. Data Protection

- Responses include only required fields; errors do not expose stack traces, SQL or internal ids beyond need.
- Passwords are hashed with a slow algorithm (bcrypt, scrypt, Argon2); other secrets are encrypted at rest when required.
- Personal data in logs is minimized or masked; retention and deletion follow the documented rules.
- New migrations do not drop or expose data unintentionally and have a safe rollout for existing rows.

## 6. Sessions And Tokens

- Tokens are validated fully (signature, issuer, audience, expiry); no `alg: none` or unverified decoding used for decisions.
- Token lifetime is limited; refresh and revocation work; logout invalidates server-side state when there is any.
- Password reset, magic links and verification codes are single-use, expire and are not guessable.

## 7. Abuse And Resource Limits

- Public and authentication endpoints have rate limiting or another abuse control.
- Pagination limits, payload size limits and query complexity limits exist for list or search endpoints.
- Expensive operations (AI/OCR calls, exports, emails) cannot be triggered unboundedly by one user.

## 8. Configuration And Infrastructure

- CORS allows only the expected origins; credentials are not combined with wildcard origins.
- Debug modes, admin consoles and verbose errors are disabled outside development.
- Secrets come from environment or a secret manager; infrastructure files in the diff (Docker, CI, IaC) do not embed them.
- Containers and services run with least privilege; new ports or public resources are intentional.
