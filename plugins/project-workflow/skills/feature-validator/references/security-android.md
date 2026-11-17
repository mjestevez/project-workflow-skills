# Android Security Checks

Apply on top of the common checks in `security-checklist.md` when the feature touches the Android app. Reference: OWASP MASVS. Check only the sections the feature touches.

## 1. Local Storage

- Credentials, tokens and keys are protected with the **Android Keystore** (directly or through an encryption layer backed by it), never in plain `SharedPreferences`, DataStore, files or Room.
- Sensitive files live in internal storage (`filesDir`, `noBackupFilesDir` for data that must not be backed up), not in shared or external storage.
- `android:allowBackup` and backup rules (`dataExtractionRules` / `fullBackupContent`) exclude sensitive data.
- Caches and temporary files do not keep sensitive data longer than needed.

## 2. Permissions And Privacy

- The manifest declares only the permissions the feature needs; dangerous permissions are requested at the moment of use, with a rationale.
- The app prefers permission-less APIs: Photo Picker instead of `READ_MEDIA_IMAGES`, camera intents or CameraX with `CAMERA` only when needed, scoped storage instead of broad storage access.
- Denied, "only this time" and permanently denied states are handled (explanation and path to Settings) and covered by a scenario or manual check.
- The Play Data safety declaration stays consistent with the data the feature collects or sends.
- Photo metadata (EXIF location) is stripped before storing or sending images when it is not needed.

## 3. Components And Intents

- New activities, services, receivers and providers are `android:exported="false"` unless they must be public; public ones are protected by permissions and validate every extra.
- Intent extras, deep links and App Links are treated as untrusted input; sensitive actions require confirmation.
- `PendingIntent`s use `FLAG_IMMUTABLE` unless mutability is required, with explicit intents.
- Content providers and `FileProvider` paths expose only the intended files; no path traversal through URIs.
- Implicit intents do not carry sensitive data.

## 4. Network

- Cleartext traffic is disabled (`usesCleartextTraffic="false"` or a Network Security Config); any exception is justified and scoped to domains.
- No custom `TrustManager` / `HostnameVerifier` that accepts everything.
- Certificate pinning only when the plan requires it, with backup pins and a rotation plan.
- Requests to AI/OCR or other paid services do not embed long-lived API keys in the APK/AAB (including `BuildConfig` and resources); they go through a backend or short-lived tokens.

## 5. Data Leakage

- No personal data, tokens or full payloads in `Log`, Timber, analytics or crash reporting in release builds.
- Sensitive screens use `FLAG_SECURE` when the plan requires it (screenshots and recents).
- Sensitive inputs disable suggestions and use the right `inputType`; clipboard is not used for secrets (or marked sensitive on Android 13+).

## 6. WebView

- JavaScript is enabled only when needed; `addJavascriptInterface` exposes minimal, validated methods and only to trusted content.
- File and content access in WebView are disabled unless needed (`allowFileAccess`, `allowContentAccess`).
- Only trusted origins are loaded; `shouldOverrideUrlLoading` blocks unexpected schemes.

## 7. Code And Build

- No secrets in `build.gradle(.kts)`, `gradle.properties` committed to the repo, `local.properties`, resources or assets.
- Release builds are minified (R8) and not debuggable; debug-only code and tools are in debug source sets or behind `BuildConfig.DEBUG`.
- Dependencies come from trusted repositories with pinned versions (version catalog), and the Gradle wrapper checksum is not altered.
- Signing keys and keystore passwords are never committed.

## 8. Authentication (When Applicable)

- `BiometricPrompt` unlocks a Keystore key (`CryptoObject`) rather than only gating UI with a boolean.
- OAuth flows use Custom Tabs (AppAuth) with PKCE; tokens go to Keystore-backed storage.
