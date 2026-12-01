# mobile-app — the native companion (V2-870)

A Capacitor 7 app that is **one full-screen WebView showing the engine's own `/m` shell** (`frontend/mobile/`,
V2-124). There is no second UI: the shell's bar (orb in the centre) is the whole UI, and this project only lends it
the device's hands. Where it sits among the other surfaces: `.meshkore/docs/architecture/zaelar-surfaces.md`.

```
mobile-app/
├─ ios/       iPhone (first) — iPad later in the same target
├─ android/   Android phones — the same app, the same shell, parity with iOS 1.0 (below)
├─ www/       the app's own glue (`in-app.js`) and the page shown when the engine cannot be reached — never a copy of the shell
└─ scripts/   version, icons, simulator, device, archive, upload
```

iPad: 1.0 ships iPhone-only (`TARGETED_DEVICE_FAMILY = 1`, the only place that says so); iPad joins later in the same
target (device family `1,2`), with the shell it gets (`/m` or the desktop `/`) still to be decided.

- App id: `com.zaelar.app` (fixed forever — changing it breaks updates and deep links). Name: Zaelar.
- Minimum iOS: 16. Dependencies: Swift Package Manager (`ios/App/CapApp-SPM`), no CocoaPods.

## What is native and what is not

| Native (the app) | Web (the engine's `/m` shell) |
|---|---|
| `AVAudioSession` `playAndRecord`, mode `default`, speaker by default, Bluetooth output over A2DP only (stereo, never the hands-free profile; the mic stays the phone's); set at launch and on every foreground (`AppDelegate.swift`) | Everything you see and touch: dock, orb, deck, sheets, chat |
| Plugins: Keyboard (`resize: native`, dark keys, no form accessory bar), Haptics, App, Geolocation, and the app's own `ZaelarDevice` (`DevicePlugin.swift`: device capabilities + an activity session — location with the screen locked, Bluetooth heart rate, motion activity, altitude; `docs/modules/zaelar-device-bridge.md`) | Voice v1: the LiveKit WebRTC client inside the WebView, foreground only |
| Permission sentences (EN + ES `InfoPlist.strings`) for microphone, camera, location, Bluetooth and motion; iOS asks on first use, never at launch. The camera serves the face that looks at the person (frames processed on the phone), photos shared with the agent and video calls; motion also reads the head's attitude from AirPods (`window.ZaelarNative.headMotion`, V2-928 T10). Background modes: `location`, `bluetooth-central`, only used inside an activity the person starts, and `audio`: a voice conversation the person started keeps going with the screen locked | Safe-area layout (`viewport-fit=cover` + `env(safe-area-inset-*)`) |
| `www/in-app.js`, the app's glue (below); light status bar; portrait on iPhone | Sign-in, session, i18n strings — all served by the engine |
| `www/index.html`, shown only when the origin cannot be loaded (or answers 502/503/504): it retries on its own while the app is in the foreground (2 s, 4 s, 8 s, 15 s, then every 30 s), and at once on ↻ or on coming back to the foreground | |

Capacitor's own WebView setup already provides what in-WebView voice needs: inline media playback, no user gesture
required for playback, no scroll bounce, and microphone/motion permission granted to the page (the system asks the
user once, for the app). `capacitor.config.ts` adds `contentInset: never`, the dark background and
`limitsNavigationsToAppBoundDomains: false`.

## Which engine it opens

The WebView loads `<origin>/m` directly. The shell calls **relative** `/api/...` URLs and imports modules shared
with the desktop app, so loading it from the engine's own origin keeps everything working with no change to
`frontend/mobile/`. Bundling a copy of the shell inside the app is deferred: a bundled copy would be a second
origin with no API behind it, and needs an API-base seam in the shell first (V2-870 §1).

The origin is a **build-time** setting, read by `cap sync` from the environment:

```bash
npm install
ZAELAR_ORIGIN=http://localhost:43917 npm run sync   # the default when unset: a self-hosted engine on this Mac
ZAELAR_ORIGIN=https://engine.example.org npm run sync
```

- A plain `http://` origin turns on `server.cleartext` (local/LAN engines); an `https://` origin does not.
- If the origin's sign-in page lives on another host, list it so the WebView follows it in-page instead of handing
  it to Safari: `ZAELAR_ALLOW_NAVIGATION="auth.example.org" ZAELAR_ORIGIN=... npm run sync`.
- Switching servers at runtime («my server» inside the app) is a follow-up; today it means a re-sync and rebuild.

## Run in the simulator against a local engine

Needs full Xcode (Command Line Tools alone have no `simctl`) with an iOS simulator runtime, and Node ≥ 20.

```bash
cd mobile-app
npm install
npm run sync        # ZAELAR_ORIGIN defaults to http://localhost:43917
npm run ios:run     # pick a simulator; or: npx cap run ios --target <udid>
```

The simulator shares the Mac's network, so `localhost:43917` is the engine running on the Mac. A self-hosted engine
treats the simulator's WebView like any other local browser: the shell mints its UI cookie on the first `GET /m`.

`npm run ios:open` opens the project in Xcode (signing, a real device, the debugger). Without the Capacitor CLI:

```bash
xcodebuild -project ios/App/App.xcodeproj -scheme App -sdk iphonesimulator \
  -destination 'generic/platform=iOS Simulator' -derivedDataPath ios/DerivedData build
xcrun simctl install booted ios/DerivedData/Build/Products/Debug-iphonesimulator/App.app
xcrun simctl launch booted com.zaelar.app
```

## On a real iPhone

```bash
ZAELAR_ORIGIN=https://engine.example.org ZAELAR_ALLOW_NAVIGATION=signin.example.org \
  TEAM=<team id> npm run ios:device          # builds, installs and launches on the connected phone
```

`scripts/ios-device.sh` signs with the team in `TEAM` (Xcode › Settings › Accounts; a free personal team works, its
builds expire after 7 days), builds for `generic/platform=iOS` (so a phone on a newer iOS than this Xcode still
works), installs with `devicectl` on the first paired iPhone (or the device id given) and leaves the opening to the
icon. A free team's app must be trusted once on the phone: Settings › General › VPN & Device Management. If the team cannot register
`com.zaelar.app`, `BUNDLE_ID=com.zaelar.app.dev` overrides it for that build only (build settings on the command
line; the project keeps `com.zaelar.app`).

Voice needs an **https** origin. A phone reaches a self-hosted engine on the Mac only by its LAN address
(`HOST=0.0.0.0 ./zaelar start`, then `ZAELAR_ORIGIN=http://192.168.x.y:43917`), which shows the screen but has no
voice: a plain-http address is not a secure context, so the WebView gives it no microphone, and a local LiveKit
announces itself on the loopback. Use a hosted engine (or an https tunnel to the Mac) for voice.

## Session

The WKWebView keeps the origin's cookies in the app's persistent data store, so a session cookie with an expiry
survives killing and relaunching the app. A cookie without an expiry (a per-boot or browser-session cookie) does
not: on relaunch the shell obtains a new one the way a fresh browser tab would. The app adds no login screen of its
own; whatever the origin does for an unauthenticated `/m` (a redirect to its sign-in page) happens in-page.

## The app's own glue (`www/in-app.js`)

Injected by `MainViewController.swift` at document start into every main-frame page, so it works with any engine
version and never runs in a browser. It acts only on the configured engine's origin (any other page the WebView
follows in-page is left alone). It hides the shell's top banner (its «add to Home Screen» and browser-notification
offers belong to a browser tab, never to the app), marks `<html class="in-app" data-platform="ios">` — CSS (the shell's
and the website's) adapts without sniffing user agents — and gives a light haptic tick on the dock, the orb and send
buttons. Capacitor also injects its bridge into every page, remote origin included, so the shell can ask
`window.Capacitor.isNativePlatform()` (`services/push.js` uses it: no «add to Home Screen» offer inside the app) and
reach plugins as `window.Capacitor.Plugins.<Name>` — never through an npm import, since the shell is served by the
engine, not bundled. The user agent ends in `ZaelarApp/<version> (ios)`: a hint for the engine, never a credential.

## The page's native bridges (`window.ZaelarNative`)

Defined by `www/in-app.js`, so they exist only inside the app; a page feature-detects them and works without them.

| Bridge | Contract | Native side |
|---|---|---|
| `headMotion` (V2-928 T10) | `available()` → Promise<boolean>; `start(cb)` → Promise<boolean>, `cb({yaw, pitch, t})` in radians and epoch ms; `stop()` → Promise. iOS only; Android answers `false` | `DevicePlugin.swift` (`CMHeadphoneMotionManager`) |
| `audio` (V2-930) | `available()` → Promise<boolean>; `route()` → Promise<`{output, name, speakerForced}` \| null>, `output` ∈ speaker · earpiece · bluetooth · headphones · usb · airplay · car · other · none; iOS adds `outputPort`/`inputPort` (the system's port type, e.g. `BluetoothA2DPOutput` vs `BluetoothHFP`), `inputName`, `sampleRate`, `outputChannels`, `mode`, `options`, `category`, `outputs` (every output port of the route), `availableInputs`; `setSpeaker(on, by)` → Promise<route \| null> (on: the loudspeaker even where the system would use the earpiece — on iOS refused while an external output is connected; off: the system's choice again; every ask is also an `onRouteChange` event with `reason: speaker_asked`, `by`, `applied`); `onRouteChange(cb)` → Promise<unsubscribe>, `cb(route + {reason})`, reason ∈ device_added · device_removed · override · category · wake · no_route · configuration · other; `onInterruption(cb)` → Promise<unsubscribe>, `cb({phase: began · ended · reset, shouldResume?, reason?, t})` — a call, Siri, another app's audio. iOS and Android | `AudioPlugin.swift` (`AVAudioSession` notifications, `overrideOutputAudioPort`) · `AudioPlugin.java` (`AudioDeviceCallback`, the communication device, the audio mode for calls — no phone-state permission) |

`audio` never sets a **level**. iOS has no public way to scale what a WKWebView plays and the system volume is the
person's, so the agent's voice level stays the page's own — a Web Audio gain where WebKit is the engine, the element's
volume elsewhere (engine `frontend/app/services/volume.js`). Nor does it touch the session's category: the app sets it
once (`AppDelegate.swift`) and WebKit drives it while the page captures. The engine's `services/native-audio.js`
listens: the end of an interruption resumes the context the voice gain plays in; route changes and interruptions go
to the session's trace.

## The screen as a sensor

`frontend/app/services/device.js` is one door for location (one fix or a watch), motion and compass: the native
plugin inside the app, the Web API in a browser, every failure a value. Apps (widgets) reach it as
`await ctx.device()` (contract in `widgets/AGENTS.md`). No widget uses it yet: it is the seam the phone's sensor apps
will be built on, not a feature by itself.

## Measured in the simulator

Xcode 26.6, iPhone 17 Pro simulator (iOS 26.5):

- the shell renders with the dock where a native tab bar sits and a light status bar; the chat is a full screen and,
  with the keyboard up, keeps its header and puts the composer on the keys;
- a typed line reaches the engine and the WebView joins the LiveKit room (WebRTC works in WKWebView);
- a sign-in page on another host renders in-page when listed in `ZAELAR_ALLOW_NAVIGATION`; every path of the origin's own host stays in-app (it is always in the list);
- location: the system dialog shows the app's sentence and a fix comes back from the plugin.

Not verifiable in the simulator: the microphone, the audio route and haptics — real-device steps.

## What App Review checks inside the app

The shell behaves differently only where `inNativeApp()` (`frontend/app/core/native.js`) is true:

- **No purchase path** (3.1.3(f)): the out-of-Energy notice and the menu's Energy row open the account page without
  `#buy`, in the system browser (a new window leaves the app), and say «your account», never «top up».
- **A yes before the AI services** (5.1.2(i)): `mobile/app/shell/ai-consent.js` + `AiConsentSheet.js` ask before the
  first turn; until the yes the always-on voice does not start and the orb, the mic/speaker hand-off and the chat send
  open the question instead. The answer is the engine's (`config/v2` section `consent`, written through
  `POST /api/config/v2`), so it survives reloads and reinstalls; Settings can withdraw it (which ends the voice here).
- **Account deletion reachable** (5.1.1(v)): the menu's «Delete account» row opens the account page at `#delete` in
  the system browser. The deletion itself is the account service's, not the engine's.
- **What leaves the phone**: with the agent's «Use my location» permission on (`config/v2` `privacy.location`) and the
  platform permission already granted, the shell reports a coarse position (`frontend/app/services/where.js`); the
  engine rounds it to ~1 km, names it by reverse geocoding and keeps it as the state's `here` (`nucleo/where.py`), so
  the agent can recommend places near the person. Switching the permission off forgets it. `ctx.device()` itself
  still keeps nothing: what an app on screen reads stays with that app. The engine writes no audio — the only
  recorder is a debugging tap (`mic_raw.wav`) behind `ZAELAR_RECORD_MIC`; the STT config has no retention or
  opt-out key, so each STT provider's default retention applies. Transcripts are text and are kept like any
  conversation; what is kept for debugging follows the agent's observability and obfuscation permissions
  (`.meshkore/docs/ops/zaelar-observability.md`).

## Store readiness

| File | What it carries |
|---|---|
| `ios/App/App/Info.plist` | display name, `ITSAppUsesNonExemptEncryption = false` (HTTPS only), `LSApplicationCategoryType` productivity, `UIRequiresFullScreen`, portrait, the microphone, camera, location and motion sentences (no photo-library key: nothing reads or saves it); versions read from build settings. No `UIBackgroundModes` until background voice. |
| `ios/App/App.xcodeproj` | iPhone only for 1.0 (`TARGETED_DEVICE_FAMILY = 1`; iPad later, same target), iOS 16+, `MARKETING_VERSION`/`CURRENT_PROJECT_VERSION` stamped by `scripts/version.sh` |
| `scripts/version.sh` (run by `npm run sync`) | version = `package.json` `version`; build = the engine's `update/BUILD` (`IOS_BUILD=127.1` for a second upload on the same engine build) |
| `ios/App/App/PrivacyInfo.xcprivacy` | no tracking; the store labels' data types (email, name, precise location, contacts, audio, user content, customer support, search history, user id, product interaction, diagnostics), all linked, for app functionality; required-reason API: UserDefaults (CA92.1) (Capacitor's frameworks ship their own manifests) |
| `ios/App/App/App.entitlements.template` | Associated Domains (`applinks:` + `webcredentials:`) for each host in `ZAELAR_APP_LINKS_HOST` (comma-separated), rendered only for a store build; every host must serve `/.well-known/apple-app-site-association` listing the app (`TEAMID.com.zaelar.app`) under `webcredentials`, and the App ID needs the Associated Domains capability (regenerate a manual profile after enabling it). No push entitlement yet. |
| `ios/App/App/NavigationFilter.swift` | in front of Capacitor's navigation delegate: a load superseded by another (`NSURLErrorCancelled`) or stopped by policy is not shown as an error; a main-frame 502/503/504 shows the retry page. Everything else is passed on untouched | `GatewayErrorWebViewClient.java` |
| `scripts/icons.py` (`npm run icons`) | `AppIcon.appiconset` (1024 opaque + iOS 18 dark/tinted) and the launch mark, from the designed mark: `python scripts/icons.py --source brand/icon-source.png` (`brand/logo.svg` rendered at 1024 px on transparent, the mark at 700 px). With no `--source` it draws the PWA silhouette from `frontend/mobile/icons/generate.py`'s geometry |
| `Base.lproj/LaunchScreen.storyboard` | the dark background with the mark centred, no text |
| `scripts/ios-archive.sh` (`npm run ios:archive`) | `xcodebuild archive` (generic iOS, automatic signing, `-allowProvisioningUpdates`, team `APPLE_TEAM_ID`) + `-exportArchive` (app-store-connect) → `build/ipa/App.ipa` |
| `scripts/ios-upload.sh` (`npm run ios:upload`) | `xcodebuild -exportArchive` with `destination: upload`, authenticated by an App Store Connect API key: `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8` (path to the `.p8`) |

**Signing without an Xcode account** (`ZAELAR_SIGN=manual`, `scripts/manual-signing.sh`): the certificates (`<name>.cer`
+ `<name>.key`, PEM), the profiles («Zaelar App Store», «Zaelar Dev») and any intermediate authority (Apple WWDR G3)
made in the developer portal and saved in `ZAELAR_SIGN_DIR` (default `~/.zaelar-signing`). The scripts find the
profile by name and the certificate it carries, import them into a throwaway keychain (restored and deleted on exit),
install the profile, and sign Manual with Apple Distribution (store) or Apple Development (device). The upload only
authenticates: `altool --upload-app` with the API key's id, issuer and `.p8` path.

Both store scripts refuse to run without their variables and take `--dry-run` (check inputs, print the commands).
A paid Apple Developer team is required: App Store distribution and Associated Domains are not available to a free
personal team.

**Shipping a TestFlight build, in order:**

1. Paid team in Xcode › Settings › Accounts; the app record `com.zaelar.app` created in App Store Connect.
2. An App Store Connect API key (role App Manager) saved outside the repo; its id, issuer id and `.p8` path in
   `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8`.
3. If the engine build did not move since the last upload, pick the next build number and pass `IOS_BUILD=<n>` (or
   `<build>.<n>`) **on the archive command itself**: `ios:archive` re-runs `version.sh`, so a number set only on
   `npm run sync` is stamped back to `update/BUILD` and App Store Connect refuses the duplicate.
4. `APPLE_TEAM_ID=… ZAELAR_ORIGIN=https://… ZAELAR_APP_LINKS_HOST=… ZAELAR_ALLOW_NAVIGATION=… npm run ios:archive`
5. `ASC_KEY_ID=… ASC_ISSUER_ID=… ASC_KEY_P8=… APPLE_TEAM_ID=… npm run ios:upload`
6. In App Store Connect: wait for processing, answer the export-compliance question (already answered by the
   Info.plist key), add internal testers.

## Not here yet

Background voice, native push, the share target, deep links and App Intents (V2-870 §2–§6), runtime server
switching, the apple-app-site-association file on the engine host; on Android also the device bridge (`ZaelarDevice`:
activities with the screen locked, heart-rate straps — iOS 1.1) and App Links.

## Android

The same app: one WebView on `<origin>/m`, the same `www/` (glue + offline page), the same `capacitor.config.ts`.
Minimum Android 6 (API 23), target and compile API 36 (Google Play's floor for new apps since 2026-08-31; Capacitor 7's
template says 35), Java 21. What the native side adds, file by file
(`android/app/src/main/java/com/zaelar/app/`):

| File | What it does | iOS twin |
|---|---|---|
| `InAppPlugin.java` | injects `www/in-app.js` at document start on the engine's origin only (`WebViewCompat.addDocumentStartJavaScript`; it passes `ZAELAR_APP_PLATFORM`, since it runs before Capacitor's bridge); a plugin because plugins load before the first page. Hosts in `ZAELAR_ALLOW_NAVIGATION` get a marker answering `Capacitor.isNativePlatform()` — on iOS they get Capacitor's whole bridge, on Android only the engine's origin does, and a site such as the sign-in page uses that answer to drop its cookie bar | the `WKUserScript` in `MainViewController.swift` |
| `ExternalWindowChromeClient.java` | Capacitor's chrome client (microphone and location prompts) + every new window (`window.open`, `target="_blank"`, also `window.open("")` whose location is set later) goes to the system browser — the account page, never inside the app | WKWebView's default for a new window |
| `GatewayErrorWebViewClient.java` | Capacitor's WebView client, but only a main-frame 502/503/504 (or no answer at all) brings up the retry page; any other HTTP status is shown as the engine sent it | `NavigationFilter.swift` |
| `app/build.gradle` + `AndroidManifest.xml` (`asset_statements`) | the app's side of Digital Asset Links for each host in `ZAELAR_APP_LINKS_HOST`, so Android offers the password saved for that site; the site's `/.well-known/assetlinks.json` must name `com.zaelar.app` with the SHA-256 of Play's app signing key (`delegate_permission/common.get_login_creds`) | `webcredentials:` in `App.entitlements.template` |
| `AudioPlugin.java` | `window.ZaelarNative.audio` (contract above): the route, forcing the loudspeaker (the communication device on Android 12+, `setSpeakerphoneOn` before), device and communication-device changes, a call seen through the audio mode (Android 12+) | `AudioPlugin.swift` |
| `MainActivity.java` | edge-to-edge on every version; the WebView between the system bars and above the keyboard (an Android WebView reads `env(safe-area-inset-*)` as 0, so the margins are native); light bar icons on the dark background; Back = the WebView's history, then the app to the background (the App plugin's own handler, which stops at the start, is off) | `contentInset: never`, Keyboard `resize: native`, light status bar |

- **Voice**: WebRTC inside the WebView. Chromium switches the audio to communication mode (echo cancellation,
  speaker by default, Bluetooth headsets) by itself; the manifest gives it `RECORD_AUDIO` + `MODIFY_AUDIO_SETTINGS`,
  and the system asks for the microphone the first time the page wants it.
- **Permissions** (`AndroidManifest.xml`): internet, microphone, audio settings, camera, coarse + fine location (Android 12+
  lets the person grant only approximate). Asked on first use, never at launch. Nothing for notifications, background
  location or Bluetooth until a feature uses them; CAMERA (with `android.hardware.camera` optional) serves the face, photos and video calls. `allowBackup` is off: the session cookie stays on the device.
- **Look**: portrait; Android 12+ splash = the mark on `#0a0f16`; adaptive icon (mark on black, as on iOS) with a
  monochrome layer for themed icons — all from `npm run icons -- --android --source brand/icon-source.png`, which also
  writes `build/store/play-icon-512.png` for the listing.
- **User agent** ends in `ZaelarApp/<version> (android)`; `<html class="in-app" data-platform="android">`.

### Run in the emulator against a local engine

Needs a JDK 21 (`JAVA_HOME`) and the Android SDK (`ANDROID_HOME`) with platform-tools,
`platforms;android-36`, `build-tools;35.0.0`, the emulator and a system image, and an emulator running (`emulator -avd <name>`).

```bash
cd mobile-app
npm install
npm run android:run   # ZAELAR_ORIGIN defaults to http://localhost:43917; adb reverse maps it to this Mac
```

`localhost` inside the emulator is the emulator itself: `scripts/android-run.sh` runs `adb reverse` for a localhost
origin so the engine on the Mac answers, and a localhost origin stays a secure context (the microphone works). A phone
by USB works the same way. Voice does not connect in the emulator against a local engine: `adb reverse` carries TCP
only and Chromium drops loopback ICE candidates, so the WebRTC media never flows — the screen, the sign-in, the
keyboard, location and the external windows are measurable there; voice is measured on a phone against an https
engine (as on iOS, where the simulator has no real microphone). `npm run android:open` opens the project in Android Studio.

### The store bundle

Versions are read by `android/app/build.gradle` at build time: `versionName` = `package.json` `version`,
`versionCode` = the engine's `update/BUILD` × 10 (`ANDROID_VERSION_CODE` for a second upload on the same engine build).

```bash
ZAELAR_ORIGIN=https://… ZAELAR_ALLOW_NAVIGATION=… \
ANDROID_UPLOAD_KEYSTORE=/path/outside/the/repo/upload.jks ANDROID_UPLOAD_KEYSTORE_PASSWORD=… \
npm run android:bundle    # → build/aab/Zaelar-<version>-<code>.aab, signed with the upload key; --dry-run to check
```

Play App Signing keeps the key that signs what people install; the upload key only proves the bundle is ours (a lost
one is reset in the console). The keystore and its passwords never enter a repository (`android/.gitignore` refuses
`*.jks`/`*.keystore`). The first bundle of a new app is uploaded in the Play Console by hand; later ones can go through
the Play Developer API with a service account.

## Generated (not tracked)

`node_modules/`, `package-lock.json` (`package.json` pins exact versions instead), `www/origin.js` (written by
`capacitor.config.ts` at sync), `ios/App/App/public/`, `ios/App/App/capacitor.config.json`, `ios/App/App/config.xml`,
`ios/capacitor-cordova-ios-plugins/`, build outputs and `DerivedData/`; on Android `android/app/src/main/assets/public/`,
the generated `capacitor.config.json`/`capacitor.plugins.json`/`config.xml`, `android/capacitor-cordova-android-plugins/`,
`android/local.properties` and `build/` folders.
