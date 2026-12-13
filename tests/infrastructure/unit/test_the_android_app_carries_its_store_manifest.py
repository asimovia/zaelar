"""V2-870 — the Android app carries what Google Play reads: the manifest's permissions, the target API, the app id and a
release build that is never signed from the repository.

Play refuses an upload whose target API is below the year's floor, and every permission in the manifest must match
the Data safety form and the store listing: a permission added here without its declaration is a rejection that arrives
days later. The set is exact on purpose — notifications, background location and Bluetooth come with the features that
use them (and with their own Play declarations), never ahead of them. The camera came with V2-928 T10: the face that
looks at the person, photos for the agent and video calls.
"""
from __future__ import annotations

import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ANDROID = ROOT / "mobile-app" / "android"
MANIFEST = ANDROID / "app" / "src" / "main" / "AndroidManifest.xml"
APP_GRADLE = ANDROID / "app" / "build.gradle"
VARIABLES = ANDROID / "variables.gradle"
NS = "{http://schemas.android.com/apk/res/android}"
TARGET_FLOOR = 36   # Google Play: new apps and updates target API 36 from 2026-08-31 (extension to 2026-11-01)

PERMISSIONS = {"INTERNET", "RECORD_AUDIO", "MODIFY_AUDIO_SETTINGS", "CAMERA", "ACCESS_COARSE_LOCATION",
               "ACCESS_FINE_LOCATION"}


def _manifest() -> ET.Element:
    return ET.parse(MANIFEST).getroot()


def test_the_manifest_asks_for_exactly_what_the_app_uses() -> None:
    declared = {p.get(f"{NS}name").removeprefix("android.permission.") for p in _manifest().iter("uses-permission")}
    assert declared == PERMISSIONS, declared ^ PERMISSIONS
    features = {f.get(f"{NS}name"): f.get(f"{NS}required") for f in _manifest().iter("uses-feature")}
    assert all(v == "false" for v in features.values()), "a required feature hides the app from phones without it"
    # CAMERA implies a REQUIRED camera feature unless it is declared optional: phones without one would not see the app.
    assert features.get("android.hardware.camera") == "false", "declare the camera optional next to CAMERA"


def test_the_webview_turns_a_page_camera_or_microphone_request_into_the_runtime_permission() -> None:
    src = (ANDROID / "app" / "src" / "main" / "java" / "com" / "zaelar" / "app" / "ExternalWindowChromeClient.java").read_text()
    assert "RESOURCE_VIDEO_CAPTURE)) out.add(Manifest.permission.CAMERA)" in src
    assert "RESOURCE_AUDIO_CAPTURE" in src and "Manifest.permission.RECORD_AUDIO" in src
    assert "extends BridgeWebChromeClient" in src, "Capacitor's file chooser (camera capture for <input capture>) is inherited"
    assert "onShowFileChooser" not in src, "the inherited chooser opens the camera; an override here must keep that"


def test_the_application_keeps_its_session_on_the_device() -> None:
    app = _manifest().find("application")
    assert app.get(f"{NS}allowBackup") == "false", "a cloud backup would carry the session cookie to another device"
    activity = app.find("activity")
    assert activity.get(f"{NS}windowSoftInputMode") == "adjustResize"
    assert activity.get(f"{NS}screenOrientation") == "portrait"


def test_the_app_id_and_the_target_api_are_what_play_expects() -> None:
    gradle = APP_GRADLE.read_text()
    assert 'applicationId "com.zaelar.app"' in gradle, "the app id is fixed forever: changing it is a new app"
    variables = VARIABLES.read_text()
    target = int(re.search(r"targetSdkVersion = (\d+)", variables).group(1))
    compile_ = int(re.search(r"compileSdkVersion = (\d+)", variables).group(1))
    assert target >= TARGET_FLOOR and compile_ >= target, (target, compile_)


def test_the_release_is_signed_only_from_the_environment() -> None:
    gradle = APP_GRADLE.read_text()
    assert "System.getenv('ANDROID_UPLOAD_KEYSTORE')" in gradle
    assert "signingConfigs.debug" not in gradle, "a release signed with the debug key is refused by Play"
    tracked = subprocess.run(["git", "ls-files", "mobile-app"], cwd=ROOT, capture_output=True, text=True).stdout
    assert not re.search(r"\.(jks|keystore)$", tracked, re.M), "a keystore never enters the repository"


def test_the_glue_is_injected_on_the_engine_origin_only() -> None:
    plugin = (ANDROID / "app/src/main/java/com/zaelar/app/InAppPlugin.java").read_text()
    assert 'asset("public/in-app.js")' in plugin
    assert "Collections.singleton(origin)" in plugin, "the glue must never run on another site the WebView opens"


def test_saved_passwords_are_claimed_only_for_the_configured_hosts() -> None:
    meta = {m.get(f"{NS}name"): m.get(f"{NS}resource") for m in _manifest().iter("meta-data")}
    assert meta.get("asset_statements") == "@string/asset_statements"
    gradle = APP_GRADLE.read_text()
    assert "resValue 'string', 'asset_statements', assetStatements" in gradle
    assert "System.getenv('ZAELAR_APP_LINKS_HOST')" in gradle   # unset: an empty list, nothing is claimed


def test_only_a_gateway_status_brings_up_the_retry_page() -> None:
    java = ANDROID / "app" / "src" / "main" / "java" / "com" / "zaelar" / "app"
    client = (java / "GatewayErrorWebViewClient.java").read_text()
    assert re.search(r"status == 502 \|\| status == 503 \|\| status == 504", client)
    assert "new GatewayErrorWebViewClient(bridge)" in (java / "MainActivity.java").read_text()


def test_the_audio_bridge_reads_the_route_and_never_sets_a_level() -> None:
    """`window.ZaelarNative.audio` on Android: the same plugin name and events as iOS, registered before the bridge;
    a call is read from the audio mode (no phone-state permission), and no stream volume is ever written."""
    java_dir = ANDROID / "app" / "src" / "main" / "java" / "com" / "zaelar" / "app"
    src = (java_dir / "AudioPlugin.java").read_text()
    assert '@CapacitorPlugin(name = "ZaelarAudio")' in src
    for name in ("available", "route", "setSpeaker"):
        assert re.search(rf"@PluginMethod\s+public void {name}\(PluginCall", src), name
    assert 'tell("audioRoute"' in src and 'tell("audioInterruption"' in src and "notifyListeners(event, e)" in src
    code = "\n".join(l for l in src.splitlines() if not l.strip().startswith(("*", "/*", "//")))
    for banned in ("setStreamVolume", "adjustStreamVolume", "adjustVolume", "requestAudioFocus"):
        assert banned not in code, f"the audio bridge must not {banned}: the volume is the person's, the focus the WebView's"
    assert "registerPlugin(AudioPlugin.class)" in (java_dir / "MainActivity.java").read_text()
    assert "READ_PHONE_STATE" not in MANIFEST.read_text()
