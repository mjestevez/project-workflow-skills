# Feature Security Checklist

Use this checklist during feature validation. It is portable: do not assume any security plugin or scanner is available.

It is not a full repository audit. It is a feature-scoped review anchored to:

- the feature's delta and plan,
- the implementation diff and the files it changes,
- directly supporting files needed to understand the changed security behavior.

## How To Use It

1. Apply the **common checks** below to every feature.
2. Identify the platforms the diff touches (from `AGENTS.md`, `docs/technical-discovery.md`, the project files and the changed paths) and apply **only** the matching platform checklists:

| Platform | Signals | Checklist |
|---|---|---|
| iOS | `.xcodeproj`, `Package.swift`, `*.swift`, `Info.plist`, entitlements | `security-ios.md` |
| Android | `build.gradle(.kts)`, `AndroidManifest.xml`, `*.kt` under `src/main` | `security-android.md` |
| Web frontend | `package.json` with a UI framework, `*.tsx`, `*.vue`, `*.html`, `angular.json` | `security-web.md` |
| Backend | API routes or controllers, server frameworks, migrations, jobs, queues | `security-backend.md` |

A feature can touch several platforms (e.g. an app screen plus the endpoint it calls): apply each one. Skip the checks of a section when the feature does not touch that concern, and say so in one line.

## Review Principles

- Stay diff-focused: review changed behavior and directly supporting code, not the whole repo.
- Think in source → control → sink paths: where data comes from, what checks restrict or transform it, and where it ends up.
- Preserve evidence: cite file paths, code behavior, commands or missing controls.
- Prefer concrete findings over generic advice.
- A risk that is theoretical or not exploitable in this feature is a note, not a blocking finding.
- A finding that blocks acceptance comes with a repair brief the implementer can execute.

## Common Checks

### 1. Secrets And Configuration

- No API keys, tokens, passwords, certificates, signing keys, private URLs or `.env` contents in the diff, tests, fixtures, screenshots, logs or docs.
- No unsafe default credentials.
- Values that differ per environment come from configuration, not hardcoded.
- Environment files are ignored or represented by safe examples with placeholders.

### 2. Authentication And Authorization

When the feature touches identity, sessions, roles or permissions:

- public access is intentional; everything else enforces authentication at the trusted boundary;
- role and ownership checks happen where they cannot be bypassed (server, not UI);
- revoked or expired access is respected;
- negative cases (no session, wrong role, someone else's resource) are tested or verified.

### 3. Input Handling

When the feature handles user input, files, URLs, external payloads or data from other systems:

- input is parsed and validated at the boundary (type, length, format, range);
- dangerous sinks (queries, rendering, file paths, shell, deserialization, redirects) have nearby controls;
- at least one invalid or malicious input is tested where practical.

### 4. Data Exposure And Privacy

When the feature stores, sends, renders or logs personal or sensitive data:

- only the required data is collected, returned and stored (data minimization);
- personal data does not appear in logs, analytics, crash reports, error messages or screenshots;
- one user cannot read or change another user's private data;
- data sent to third parties (AI/OCR services, analytics) is intentional, minimal and consistent with what the user was told.

### 5. External Services

When the feature calls third-party APIs, AI or OCR services, webhooks or user-provided URLs:

- endpoints come from trusted configuration, over TLS;
- credentials for paid or privileged services are not shipped where the user can extract them (client apps, frontend bundles);
- timeouts and retries are bounded; failures are handled and do not leak secrets;
- responses from external services are treated as untrusted input.

### 6. Dependencies And Tooling

When dependencies, build scripts or tooling change:

- each new dependency is necessary, maintained and from the official source;
- lockfiles change consistently with manifests;
- build or install scripts do nothing unexpected;
- generated artifacts and local build folders are ignored unless intentionally tracked.

### 7. Files And Media

When the feature captures, imports, uploads, generates or stores files or media:

- type and size limits exist;
- names and paths are sanitized and cannot escape their directory;
- untrusted files are never executed or served with an unsafe content type;
- metadata (e.g. location in photo EXIF) is stripped when it is not needed;
- temporary files are cleaned up.

### 8. Auditability And Abuse

When the feature changes access, money, destructive actions or public entry points:

- important state changes are traceable at the project's maturity level;
- destructive actions are explicit and confirmed;
- public entry points consider rate limits or abuse controls;
- errors are actionable without exposing internals.

## Finding Format

Use the validator's finding format and add:

- **Attack path**: how an attacker or unauthorized actor reaches the issue.
- **Affected asset**: user data, credential, paid service quota, admin capability…
- **Closest missing or weak control**: auth check, validation, allowlist, secure storage, escaping, parameterization…

Example:

```md
### Finding: OCR API key shipped inside the app bundle

- Severity: High
- Evidence: `App/Config/OCRConfig.swift:12` hardcodes the provider key used by `RecognitionClient`.
- Attack path: anyone can extract the key from the IPA and use the paid OCR quota.
- Affected asset: OCR provider account and billing.
- Closest missing control: keep the key server-side and call the provider through a backend proxy, or use short-lived tokens.
- Why it matters: abuse of the key costs money and can get the account suspended.
- Required change: remove the key from the app and obtain access through a controlled channel.
- Suggested implementation:
  1. Remove the key from source and history-tracked config.
  2. Add a proxy endpoint or token exchange as described in the plan.
  3. Rotate the exposed key.
- Verification after fix:
  - `grep` finds no provider key in the repo or the built bundle.
  - Recognition still works through the new channel.
```

## Acceptance Guidance

- Critical or High exploitable findings produce `revise` or `block`.
- Missing security tests for a security-sensitive feature usually produce `revise`.
- Future-facing risks outside the feature scope are notes, not blockers.
- If a full audit is needed, recommend a dedicated security review instead of overloading feature validation.
