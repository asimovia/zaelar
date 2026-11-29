"""The TRUST GATE of a daemon release: the release job runs only after every check here passed (I-03, D-11, D-13).

    python daemon/packaging/trust_gate.py release <dir> --tag <tag>     any OS: manifest, sums, what may be published
    python daemon/packaging/trust_gate.py macos   <dir>                 a Mac: Developer ID, hardened runtime, notarized
    python daemon/packaging/trust_gate.py windows <dir>                 Windows: every .exe passes `signtool verify /pa`

`<dir>` holds the files exactly as the release will attach them (the `zaelar-daemon-*` build artifacts, flattened).
Each failure is one line naming the file and the check; any failure exits 1, so the job is red and nothing is
published. The checks are made on the PUBLISHED bytes, after every step that could change them, with the tools a
user's own computer uses (`spctl`, `stapler`, `pkgutil`, `signtool`) and, for the manifest, with the installed
daemon's own verifier and the committed public key.

WHAT IT REQUIRES
  release   `update-manifest.json` + `.minisig` that verify like a client (unsigned = red); every asset the
            manifest names is present with its size and sha256; every `SHA256SUMS-<suffix>` has its Sigstore bundle
            and matches the files; the two Mac builds and their notarized `.pkg` are there and `signed`; any `.exe`
            in the release carries Authenticode — an unsigned Windows program is never published (the build uploads
            it under another name, so it cannot reach the release; Windows is then WITHHELD, and said).
  macos     each `Zaelar-*.zip`: the app's code signature is valid, by "Developer ID Application" of the expected
            Team ID (`APPLE_TEAM_ID`), with the hardened runtime; its notarization ticket is stapled; Gatekeeper
            accepts it as "Notarized Developer ID". Each `Zaelar-*.pkg`: signed by "Developer ID Installer" of that
            Team ID, stapled, accepted by Gatekeeper for install. And `verify_manifest.js` — what `get.sh` runs — under
            the real `osascript`: the manifest verifies, the same manifest with one byte changed is refused.
  windows   each `.exe`: `signtool verify /pa /tw` (a trusted chain AND a timestamp, so it stays valid after the
            certificate expires). With no `.exe` there is nothing to verify: the `release` part already refused an
            unsigned one, and the withholding is printed.

What NO script can check, and the gate therefore does not claim: that SmartScreen shows no warning (reputation is
built by Microsoft over downloads), and a first install on a clean machine. Those are the dated manual checks of the
release playbook.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent.parent))

from daemon.update import check, manifest as shape, minisign, public_keys   # noqa: E402

MAC_BUILDS = ("macos", "macos-x86_64")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _authenticode(path: Path) -> bool:
    """The PE's certificate table is not empty (header arithmetic; the real check is `signtool` in the Windows part)."""
    import importlib.util   # noqa: PLC0415
    spec = importlib.util.spec_from_file_location("_um", _HERE / "update_manifest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._authenticode(path)


def _run(cmd: list[str]) -> tuple[int, str]:
    out = subprocess.run(cmd, capture_output=True, text=True)
    return out.returncode, (out.stdout or "") + (out.stderr or "")


# ── release (any OS) ──────────────────────────────────────────────────────────────────────────────────────────

def check_release(d: Path, tag: str) -> list[str]:
    fails: list[str] = []
    data_path, sig_path = d / shape.MANIFEST_NAME, d / shape.SIGNATURE_NAME
    parsed = None
    if not data_path.is_file():
        fails.append(f"{shape.MANIFEST_NAME}: missing")
    elif not sig_path.is_file():
        fails.append(f"{shape.MANIFEST_NAME}: UNSIGNED (no {shape.SIGNATURE_NAME}) — installed daemons refuse it")
    else:
        try:
            parsed = check.verify(data_path.read_bytes(), sig_path.read_text(encoding="utf-8"), tag, public_keys())
            print(f"ok   update manifest verifies with the committed key: {parsed.version} build {parsed.build}")
        except (minisign.SignatureError, shape.ManifestError) as e:
            fails.append(f"{shape.MANIFEST_NAME}: {e}")

    if parsed is not None:
        import json   # noqa: PLC0415
        raw = json.loads(data_path.read_bytes())
        for key, asset in parsed.platforms.items():
            p = d / asset.asset
            if not p.is_file():
                fails.append(f"{asset.asset}: named by the manifest, not in the release")
            elif p.stat().st_size != asset.size or _sha256(p) != asset.sha256:
                fails.append(f"{asset.asset}: size or sha256 differs from the signed manifest")
        for key in MAC_BUILDS:
            entry = raw.get("platforms", {}).get(key)
            if not entry:
                fails.append(f"manifest: no {key} build")
            elif entry.get("signed") is not True:
                fails.append(f"manifest: the {key} build is not Developer ID signed and notarized")
            if key not in (raw.get("installers") or {}):
                fails.append(f"manifest: no notarized .pkg for {key}")
        if "windows" not in parsed.platforms:
            print("note windows: WITHHELD — no Authenticode identity yet (D-13); no Windows program is published")

    sums = sorted(d.glob("SHA256SUMS-*"))
    sums = [s for s in sums if not s.name.endswith(".sigstore.json")]
    if not sums:
        fails.append("no SHA256SUMS-<suffix> file")
    for s in sums:
        if not (d / f"{s.name}.sigstore.json").is_file():
            fails.append(f"{s.name}: no Sigstore bundle")
        for line in s.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) != 2:
                continue
            digest, name = parts
            name = name.lstrip("*")
            p = d / name
            if not p.is_file():
                fails.append(f"{s.name}: lists {name}, which is not in the release")
            elif _sha256(p) != digest:
                fails.append(f"{s.name}: {name} does not match its published hash")
    for mac in MAC_BUILDS:
        if not (d / f"SHA256SUMS-{mac}").is_file():
            fails.append(f"SHA256SUMS-{mac}: missing")

    for exe in sorted(d.glob("*.exe")):
        if not _authenticode(exe):
            fails.append(f"{exe.name}: an UNSIGNED Windows program would be published")
    return fails


# ── macOS ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _check_app(app: Path, team: str) -> list[str]:
    fails = []
    code, out = _run(["codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app)])
    if code:
        fails.append(f"{app.name}: code signature invalid\n{out}")
    code, out = _run(["codesign", "-d", "--verbose=4", str(app)])
    if "Authority=Developer ID Application:" not in out:
        fails.append(f"{app.name}: not signed by a Developer ID Application identity")
    if f"TeamIdentifier={team}" not in out:
        fails.append(f"{app.name}: Team ID is not {team}")
    if "runtime" not in next((ln for ln in out.splitlines() if ln.startswith("CodeDirectory")), ""):
        fails.append(f"{app.name}: the hardened runtime is not on")
    code, out = _run(["xcrun", "stapler", "validate", str(app)])
    if code:
        fails.append(f"{app.name}: no stapled notarization ticket\n{out}")
    code, out = _run(["spctl", "--assess", "--type", "execute", "-vv", str(app)])
    if code or "Notarized Developer ID" not in out:
        fails.append(f"{app.name}: Gatekeeper does not accept it as Notarized Developer ID\n{out}")
    return fails


def _check_pkg(pkg: Path, team: str) -> list[str]:
    fails = []
    code, out = _run(["pkgutil", "--check-signature", str(pkg)])
    if code or "Developer ID Installer:" not in out or f"({team})" not in out:
        fails.append(f"{pkg.name}: not signed by Developer ID Installer ({team})\n{out}")
    code, out = _run(["xcrun", "stapler", "validate", str(pkg)])
    if code:
        fails.append(f"{pkg.name}: no stapled notarization ticket\n{out}")
    code, out = _run(["spctl", "--assess", "--type", "install", "-vv", str(pkg)])
    if code or "Notarized Developer ID" not in out:
        fails.append(f"{pkg.name}: Gatekeeper does not accept it for install\n{out}")
    return fails


def check_js_verifier(d: Path) -> list[str]:
    """What `get.sh` runs on a Mac without minisign, run here under the REAL `osascript`: the release's manifest must
    verify with the committed key, and the same manifest with one byte changed must be refused."""
    data, sig = d / shape.MANIFEST_NAME, d / shape.SIGNATURE_NAME
    if not (data.is_file() and sig.is_file()):
        return [f"{shape.MANIFEST_NAME}: no signed manifest for get.sh's verifier to check"]
    key = _HERE.parent / "update" / "PUBLIC_KEY"
    js = ["osascript", "-l", "JavaScript", str(_HERE / "verify_manifest.js"), str(key)]
    code, out = _run(js + [str(data), str(sig)])
    if code:
        return [f"verify_manifest.js under osascript refuses the release manifest\n{out}"]
    with tempfile.TemporaryDirectory() as tmp:
        altered = Path(tmp) / data.name
        raw = bytearray(data.read_bytes())
        raw[len(raw) // 2] ^= 0x01
        altered.write_bytes(bytes(raw))
        code, out = _run(js + [str(altered), str(sig)])
        if code == 0:
            return ["verify_manifest.js under osascript ACCEPTS a manifest with one byte changed"]
    print("ok   get.sh's verifier (osascript): the manifest verifies, one changed byte is refused")
    return []


def check_macos(d: Path, team: str) -> list[str]:
    if not team:
        return ["APPLE_TEAM_ID is not set: the expected publisher cannot be checked"]
    fails = check_js_verifier(d)
    for mac in MAC_BUILDS:
        z, pkg = d / f"Zaelar-{mac}.zip", d / f"Zaelar-{mac}.pkg"
        if not z.is_file():
            fails.append(f"{z.name}: missing")
        else:
            with tempfile.TemporaryDirectory() as tmp:
                # `ditto` keeps the extended attributes and symlinks a code signature depends on; `zipfile` does not.
                code, out = _run(["ditto", "-x", "-k", str(z), tmp])
                apps = list(Path(tmp).glob("*.app"))
                if code or len(apps) != 1:
                    fails.append(f"{z.name}: does not hold exactly one .app\n{out}")
                else:
                    fails += _check_app(apps[0], team)
                    if not fails:
                        print(f"ok   {z.name}: Developer ID ({team}), hardened runtime, notarized, stapled, spctl")
        if not pkg.is_file():
            fails.append(f"{pkg.name}: missing")
        else:
            pf = _check_pkg(pkg, team)
            fails += pf
            if not pf:
                print(f"ok   {pkg.name}: Developer ID Installer ({team}), notarized, stapled, spctl install")
    return fails


# ── Windows ───────────────────────────────────────────────────────────────────────────────────────────────────

def _signtool() -> str | None:
    found = shutil.which("signtool")
    if found:
        return found
    kits = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Windows Kits" / "10" / "bin"
    candidates = sorted(kits.glob("*/x64/signtool.exe"))
    return str(candidates[-1]) if candidates else None


def check_windows(d: Path) -> list[str]:
    exes = sorted(d.glob("*.exe"))
    if not exes:
        print("note windows: WITHHELD — no Windows program in this release (D-13); nothing to verify")
        return []
    tool = _signtool()
    if not tool:
        return ["signtool.exe not found on this runner"]
    fails = []
    for exe in exes:
        code, out = _run([tool, "verify", "/pa", "/tw", "/v", str(exe)])
        if code:
            fails.append(f"{exe.name}: signtool verify /pa /tw failed\n{out}")
        else:
            signer = next((ln.strip() for ln in out.splitlines() if "Issued to:" in ln), "")
            print(f"ok   {exe.name}: Authenticode valid, timestamped · {signer}")
    return fails


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    ap.add_argument("part", choices=("release", "macos", "windows"))
    ap.add_argument("directory", type=Path)
    ap.add_argument("--tag", default=os.environ.get("GITHUB_REF_NAME", ""))
    a = ap.parse_args(argv)
    if a.part == "release":
        fails = check_release(a.directory, a.tag)
    elif a.part == "macos":
        fails = check_macos(a.directory, os.environ.get("APPLE_TEAM_ID", "").strip())
    else:
        fails = check_windows(a.directory)
    for f in fails:
        print(f"FAIL {f}")
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::error title=trust gate ({a.part})::{f.partition(chr(10))[0]}")
    print(f"trust gate {a.part}: {'RED — nothing is published' if fails else 'green'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
