# Web Frontend Security Checks

Apply on top of the common checks in `security-checklist.md` when the feature touches the browser side of a web app (SPA, SSR framework or static site). Reference: OWASP Top 10 and ASVS. Check only the sections the feature touches. For server routes, API handlers and server actions, also apply `security-backend.md`.

## 1. XSS And Rendering

- User or external content is rendered through the framework's escaping; raw HTML APIs (`dangerouslySetInnerHTML`, `v-html`, `[innerHTML]`, `bypassSecurityTrust…`) are absent or fed with sanitized content (e.g. DOMPurify).
- Markdown or rich text is rendered with a sanitizer and without raw HTML unless intended.
- URLs built from user data are validated: no `javascript:` links, open redirects or unvalidated `window.location` assignments.
- No `eval`, `new Function` or string-based timers on untrusted data.

## 2. Client/Server Boundary

- Secrets and server-only logic are never imported into client code; only intentionally public values use public env prefixes (`NEXT_PUBLIC_`, `VITE_`, `PUBLIC_`…).
- Client-side checks (hidden buttons, route guards) are UX only; authorization is enforced on the server.
- Data sent to the client contains only what the view needs (no full records with internal fields).

## 3. Session And Token Handling

- Session tokens live in `HttpOnly`, `Secure`, `SameSite` cookies; tokens in `localStorage`/`sessionStorage` are justified by the architecture and short-lived.
- State-changing requests are protected against CSRF (SameSite cookies plus tokens or framework protection).
- Logout clears client state and invalidates the session server-side.
- OAuth/OIDC in the browser uses authorization code with PKCE.

## 4. Browser Security Headers

When the feature changes pages, scripts or embedding:

- Content Security Policy is not weakened (no new `unsafe-inline` / `unsafe-eval` / wildcard sources without justification).
- Clickjacking protection (`frame-ancestors` / `X-Frame-Options`) stays in place unless embedding is intended.
- Third-party scripts are necessary, loaded from trusted sources and pinned (Subresource Integrity when served from a CDN).
- `target="_blank"` links to external sites use `rel="noopener noreferrer"`.

## 5. Data Leakage

- No personal data or tokens in URLs (query strings end up in logs, history and referrers), `console` output, analytics events or error tracking.
- Sensitive data is not cached by service workers or the HTTP cache (`Cache-Control: no-store` for private responses).
- Forms with sensitive fields use the right `autocomplete` values.

## 6. Files In The Browser

- Uploads validate type and size client-side for UX and server-side for security.
- User-provided files are previewed safely (object URLs revoked after use; SVG and HTML never injected inline).
- Downloads of generated files do not include other users' data.

## 7. Build And Dependencies

- Source maps for production are not public unless intended.
- New npm packages are necessary, maintained and not typo-squats; the lockfile is committed and consistent.
- Build output folders (`dist/`, `.next/`, `build/`) are ignored.
