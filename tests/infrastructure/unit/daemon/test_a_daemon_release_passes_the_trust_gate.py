"""A daemon release is published only through the TRUST GATE (I-03, D-11, D-13).

Pinned:
  · the committed `daemon/update/PUBLIC_KEY` is the PRODUCTION key (id A7112703E897A41B) — never again a key whose
    secret nobody holds; a secret that does not match it fails the release in the manifest job;
  · `trust_gate.py release`: an unsigned manifest is RED; a manifest signed by another key is RED; an unsigned `.exe`
    among the release files is RED; a manifest whose assets do not match is RED; a complete, signed release is green
    and says Windows is WITHHELD when there is no Windows program;
  · `verify_manifest.js` (what `get.sh` runs on a Mac without minisign) accepts a real minisign signature and refuses
    a tampered file, an altered trusted comment and another key — under Node and under `osascript` (JXA);
  · `get.sh` without minisign verifies through `osascript` and refuses a tampered manifest (macOS only);
  · the workflow: a three-system `trust-gate` job between the manifest and the release; the release reads only the
    `zaelar-daemon-*` artifacts, and an unsigned Windows build is uploaded under a name it never reads.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from daemon.update import minisign

ENGINE = Path(__file__).resolve().parents[4]
PACKAGING = ENGINE / "daemon" / "packaging"
WORKFLOW = ENGINE / ".github" / "workflows" / "daemon-artifacts.yml"
VERIFIER = PACKAGING / "verify_manifest.js"
TAG = "daemon-v9.9.9"


def _gate():
    spec = importlib.util.spec_from_file_location("trust_gate_t", PACKAGING / "trust_gate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _minisign() -> str:
    tool = shutil.which("minisign")
    if not tool:
        pytest.skip("needs the reference minisign tool")
    return tool


def _keypair(tmp: Path, name: str = "k") -> tuple[Path, Path]:
    pub, sec = tmp / f"{name}.pub", tmp / f"{name}.sec"
    subprocess.run([_minisign(), "-G", "-W", "-p", str(pub), "-s", str(sec)], check=True, capture_output=True)
    return pub, sec


def _sign(sec: Path, file: Path, comment: str = "test") -> None:
    subprocess.run([_minisign(), "-S", "-s", str(sec), "-m", str(file), "-t", comment], check=True,
                   capture_output=True)


# ── the pinned key ────────────────────────────────────────────────────────────────────────────────────────────

def test_the_committed_key_is_the_production_key():
    key = minisign.parse_public_key((ENGINE / "daemon" / "update" / "PUBLIC_KEY").read_text(encoding="utf-8"))
    assert key.key_id_hex == "A7112703E897A41B"
    old_dev = minisign.parse_public_key("RWS5qc2EVOL1xchegUwn8/65X587PpdqYyLcArXIYtgSbJjzrNY1GD27")
    assert key.key_id != old_dev.key_id, "the old development key's secret is lost: nothing it verifies can be signed"


def test_installed_daemons_also_trust_the_offline_spare_key():
    """The development key's secret was lost once and stranded every install that pinned it. From then on every
    daemon ships TWO public keys: the CI key and a spare whose secret never touches CI."""
    from daemon.update import public_keys
    ids = [k.key_id_hex for k in public_keys()]
    assert ids == ["A7112703E897A41B", "7573F8B1BFB60A5A"], ids
    spare = (ENGINE / "daemon" / "update" / "SPARE_KEY").read_text(encoding="utf-8")
    assert len([ln for ln in spare.splitlines() if ln.strip()]) == 2 and "secret" not in spare.lower()


# ── the release part ──────────────────────────────────────────────────────────────────────────────────────────

def _release(tmp: Path, sec: Path | None, exe: bytes | None = None, corrupt: bool = False) -> Path:
    d = tmp / "release"
    d.mkdir()
    platforms, installers = {}, {}
    for suffix in ("macos", "macos-x86_64"):
        z, p = d / f"Zaelar-{suffix}.zip", d / f"Zaelar-{suffix}.pkg"
        z.write_bytes(f"app {suffix}".encode())
        p.write_bytes(f"pkg {suffix}".encode())
        sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in (z, p))
        (d / f"SHA256SUMS-{suffix}").write_text(sums, encoding="utf-8")
        (d / f"SHA256SUMS-{suffix}.sigstore.json").write_text("{}", encoding="utf-8")
        platforms[suffix] = {"asset": z.name, "sha256": hashlib.sha256(z.read_bytes()).hexdigest(),
                             "size": z.stat().st_size, "signed": True}
        installers[suffix] = {"asset": p.name}
    if exe is not None:
        (d / "zaelar-daemon-windows.exe").write_bytes(exe)
    body = {"product": "zaelar-daemon", "version": "9.9.9", "build": 999, "tag": TAG, "published_at": "",
            "min_engine_build": 0, "platforms": platforms, "installers": installers, "next_key": None}
    if corrupt:
        body["platforms"]["macos"]["sha256"] = "0" * 64
    (d / "update-manifest.json").write_text(json.dumps(body), encoding="utf-8")
    if sec is not None:
        _sign(sec, d / "update-manifest.json")
    return d


@pytest.fixture
def gate(tmp_path, monkeypatch):
    pub, sec = _keypair(tmp_path)
    g = _gate()
    monkeypatch.setattr(g, "public_keys", lambda: [minisign.parse_public_key(pub.read_text())])
    return g, sec


def test_a_complete_signed_release_is_green_and_says_windows_is_withheld(gate, tmp_path, capsys):
    g, sec = gate
    assert g.check_release(_release(tmp_path, sec), TAG) == []
    assert "WITHHELD" in capsys.readouterr().out


def test_an_unsigned_manifest_is_red(gate, tmp_path):
    g, _ = gate
    fails = g.check_release(_release(tmp_path, None), TAG)
    assert any("UNSIGNED" in f for f in fails)


def test_a_manifest_signed_by_another_key_is_red(gate, tmp_path):
    g, _ = gate
    _, other = _keypair(tmp_path, "other")
    fails = g.check_release(_release(tmp_path, other), TAG)
    assert any("unknown key" in f for f in fails), fails


def test_an_unsigned_windows_program_is_never_published(gate, tmp_path):
    g, sec = gate
    unsigned_pe = b"MZ" + b"\0" * 58 + (64).to_bytes(4, "little") + b"PE\0\0" + b"\0" * 20 + b"\x0b\x02" + b"\0" * 400
    fails = g.check_release(_release(tmp_path, sec, exe=unsigned_pe), TAG)
    assert any("UNSIGNED Windows program" in f for f in fails), fails


def test_assets_that_do_not_match_the_signed_manifest_are_red(gate, tmp_path):
    g, sec = gate
    fails = g.check_release(_release(tmp_path, sec, corrupt=True), TAG)
    assert any("differs from the signed manifest" in f for f in fails), fails


def test_the_gate_exits_non_zero_when_red(tmp_path):
    out = subprocess.run([sys.executable, str(PACKAGING / "trust_gate.py"), "release", str(tmp_path), "--tag", TAG],
                         capture_output=True, text=True, cwd=ENGINE)
    assert out.returncode == 1 and "RED" in out.stdout


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("osascript"), reason="macOS only")
def test_the_macos_gate_runs_get_sh_verifier_under_the_real_osascript(tmp_path, monkeypatch):
    pub, sec = _keypair(tmp_path)
    g = _gate()
    d = _release(tmp_path, sec)
    real_run = g._run
    monkeypatch.setattr(g, "_run", lambda cmd: real_run([str(pub) if c.endswith("PUBLIC_KEY") else c for c in cmd]))
    assert g.check_js_verifier(d) == []
    (d / "update-manifest.json.minisig").unlink()
    assert g.check_js_verifier(d) != []


# ── the JavaScript verifier get.sh uses ───────────────────────────────────────────────────────────────────────

def _runners():
    out = []
    if shutil.which("node"):
        out.append([shutil.which("node"), str(VERIFIER)])
    if sys.platform == "darwin" and shutil.which("osascript"):
        out.append(["osascript", "-l", "JavaScript", str(VERIFIER)])
    return out


@pytest.mark.parametrize("runner", _runners() or [pytest.param(None, marks=pytest.mark.skip("no JS runtime"))])
def test_the_js_verifier_accepts_a_real_signature_and_refuses_every_forgery(tmp_path, runner):
    pub, sec = _keypair(tmp_path)
    data = tmp_path / "m.json"
    data.write_bytes(os.urandom(700))
    _sign(sec, data, "build=1 ref=daemon-v1")
    sig = tmp_path / "m.json.minisig"

    def run(p, f, s):
        return subprocess.run(runner + [str(p), str(f), str(s)], capture_output=True, text=True, timeout=60)

    good = run(pub, data, sig)
    assert good.returncode == 0 and "build=1 ref=daemon-v1" in good.stdout, good.stderr
    tampered = tmp_path / "t.json"
    tampered.write_bytes(data.read_bytes() + b" ")
    assert run(pub, tampered, sig).returncode != 0
    lines = sig.read_text().splitlines()
    altered = tmp_path / "a.minisig"
    altered.write_text("\n".join(lines[:2] + ["trusted comment: build=2 ref=daemon-v1"] + lines[3:]) + "\n")
    assert run(pub, data, altered).returncode != 0
    other_pub, _ = _keypair(tmp_path, "other")
    assert run(other_pub, data, sig).returncode != 0


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("osascript"), reason="macOS only")
def test_get_sh_without_minisign_verifies_through_osascript(tmp_path):
    pub, sec = _keypair(tmp_path)
    for case, tamper in (("good", False), ("bad", True)):
        root = tmp_path / case
        fx, bin_dir = root / "fx", root / "bin"
        fx.mkdir(parents=True)
        bin_dir.mkdir()
        zip_ = b"the app, zipped"
        (fx / "Zaelar-macos.zip").write_bytes(zip_)
        digest = hashlib.sha256(zip_).hexdigest()
        (fx / "SHA256SUMS-macos").write_text(f"{digest}  Zaelar-macos.zip\n", encoding="utf-8")
        (fx / "update-manifest.json").write_text(json.dumps({"sha256": digest}), encoding="utf-8")
        _sign(sec, fx / "update-manifest.json")
        if tamper:
            (fx / "update-manifest.json").write_text(json.dumps({"sha256": digest, "x": 1}), encoding="utf-8")
        shutil.copy(pub, fx / "PUBLIC_KEY")
        shutil.copy(VERIFIER, fx / "verify_manifest.js")
        marker = root / "installed"
        (fx / "install.sh").write_text(f'echo "$1" > "{marker}"\n', encoding="utf-8")
        curl = bin_dir / "curl"
        curl.write_text('#!/bin/sh\nout=""; url=""\n'
                        'while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift 2;; -*) shift;; *) url="$1"; shift;; esac; done\n'
                        'src="$FX/${url##*/}"\n[ -f "$src" ] || exit 22\n'
                        'if [ -n "$out" ]; then cp "$src" "$out"; else cat "$src"; fi\n', encoding="utf-8")
        curl.chmod(0o755)
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(root), "TMPDIR": str(root), "FX": str(fx),
               "ZAELAR_DAEMON_TAG": "v9.9.9"}
        out = subprocess.run(["bash", str(PACKAGING / "get.sh")], capture_output=True, text=True, timeout=60, env=env)
        if tamper:
            assert out.returncode != 0 and not marker.exists() and "does not verify" in out.stderr
        else:
            assert out.returncode == 0, out.stderr
            assert marker.exists() and "update manifest ok" in out.stdout


# ── the workflow ──────────────────────────────────────────────────────────────────────────────────────────────

def test_the_release_waits_for_the_trust_gate_on_three_systems():
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    gate = jobs["trust-gate"]
    assert set(gate["needs"]) == {"build", "manifest"}
    parts = {(m["os"], m["part"]) for m in gate["strategy"]["matrix"]["include"]}
    assert parts == {("ubuntu-latest", "release"), ("macos-latest", "macos"), ("windows-latest", "windows")}
    run = next(s["run"] for s in gate["steps"] if "trust_gate.py" in str(s.get("run", "")))
    assert "${{ matrix.part }}" in run
    assert "trust-gate" in jobs["release"]["needs"]
    download = next(s for s in jobs["release"]["steps"] if "download-artifact" in str(s.get("uses", "")))
    assert download["with"]["pattern"] == "zaelar-daemon-*"
    upload = next(s for s in jobs["build"]["steps"] if "upload-artifact" in str(s.get("uses", "")))
    assert "unsigned-build-windows" in upload["with"]["name"] and "steps.identity.outputs.windows" in upload["with"]["name"]
    assert not "unsigned-build-windows".startswith("zaelar-daemon-")
