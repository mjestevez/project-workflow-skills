# iOS Security Checks

Apply on top of the common checks in `security-checklist.md` when the feature touches the iOS app. Reference: OWASP MASVS. Check only the sections the feature touches.

## 1. Local Storage

- Credentials, tokens and secrets live in the **Keychain**, with an accessibility class no broader than needed (e.g. `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`), never in `UserDefaults`, plist files or plain files.
- Sensitive files written to disk use Data Protection (`.completeFileProtection` or the strongest class compatible with background needs).
- Sensitive data is not stored in caches, `tmp`, `URLCache` or SwiftData/Core Data stores without a reason; what is stored there is expected to be readable from a device backup.
- Files that must not be backed up set `isExcludedFromBackup`.

## 2. Permissions And Privacy

- Every permission used (camera, photo library, location, microphone, contacts…) has its `NS…UsageDescription` in `Info.plist`, with an honest, specific text.
- The app requests the narrowest access: e.g. `PHPickerViewController` (no permission needed) or limited library access instead of full library access when possible; permission is requested at the moment of use, not at launch.
- Denied or limited permission is handled gracefully (explanation and path to Settings), and is covered by a scenario or manual check.
- The privacy manifest (`PrivacyInfo.xcprivacy`) declares collected data types and required-reason APIs used by the feature (e.g. `UserDefaults`, file timestamps, disk space).
- Photo metadata (location, device) is stripped before storing or sending images when it is not needed.

## 3. Network

- App Transport Security stays enabled; any `NSAppTransportSecurity` exception is justified and scoped to specific domains.
- Custom `URLSessionDelegate` trust handling does not accept invalid certificates.
- Certificate or public-key pinning is used only when the plan requires it, and has a rotation strategy.
- Requests to AI/OCR or other paid services do not embed long-lived API keys in the binary; they go through a backend or short-lived tokens.

## 4. Data Leakage

- No personal data, tokens or full image payloads in `print`, `os_log`/`Logger` (use privacy redaction: `\(value, privacy: .private)`), analytics or crash reporting.
- Sensitive screens consider the app switcher snapshot (hide content on `scenePhase` change) and screenshot exposure when the plan requires it.
- Sensitive text fields disable autocorrection and use `textContentType` / secure entry where applicable; sensitive data is not left on `UIPasteboard`.

## 5. Inter-App Communication

- Custom URL schemes and universal links validate every parameter as untrusted input and do not trigger sensitive actions without confirmation.
- App extensions, App Groups and shared containers expose only what the extension needs.
- Universal links are preferred over custom schemes for anything that carries data.

## 6. Code And Build

- No secrets in `Info.plist`, `.xcconfig` files committed to the repo, asset catalogs or bundled JSON.
- Debug-only code (test menus, mock servers, verbose logging, disabled checks) is behind `#if DEBUG` and not reachable in Release.
- Entitlements added by the feature are necessary and minimal.
- Swift Package dependencies are pinned (`Package.resolved` committed) and come from the expected source.
- Web content in `WKWebView` loads trusted sources only; JavaScript bridges (`WKScriptMessageHandler`) validate messages.

## 7. Authentication (When Applicable)

- Biometric authentication (`LocalAuthentication`) protects a Keychain item (`SecAccessControl`) rather than only gating UI with a boolean.
- Sign in with Apple / OAuth flows use `ASWebAuthenticationSession` and PKCE; tokens go to the Keychain.
