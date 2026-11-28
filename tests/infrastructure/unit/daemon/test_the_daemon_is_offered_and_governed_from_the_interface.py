"""The daemon as a PRODUCT, not a process (V2-575 · P1).

The other daemon nodes prove the thing works. This one proves somebody can GET it and STEER it: the icon knows
whether it is there, the screen hands over the right installer for the right machine, and the folder grant is
a deliberate act by the person in front of the screen rather than something a page they visited can do for
them.

THE TWO FAILURE DIRECTIONS ARE BOTH HERE, and the second is the one that gets skipped. A proxy that refuses
every browser is trivially safe and completely useless — the legitimate caller of `/api/daemon/*` IS a browser,
ours. So each guard is checked with a hostile request AND with the ordinary one it must not break.
"""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from server import daemon_api

ENGINE = Path(__file__).resolve().parents[4]


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    """A self-host engine whose state directory is empty: nothing installed, nothing running. The state
    directory is redirected at `_state_dir` rather than through the environment so the test can never read —
    or create — the real one belonging to whoever is running the suite."""
    monkeypatch.setattr(daemon_api, "_state_dir", lambda: tmp_path / "config" / "daemon")
    monkeypatch.setattr(daemon_api, "_is_cloud", lambda: False)
    app = FastAPI()
    app.include_router(daemon_api.router)
    return TestClient(app)


# ── the screen can do its job before anything is installed ────────────────────────────────────────────────

def test_with_nothing_installed_the_screen_still_has_an_installer_to_offer(client):
    """The state the download surface exists FOR. An earlier shape returned the download block only once the
    engine had seen a daemon, which is exactly backwards: the person who needs the file is the one who has
    never had it."""
    body = client.get("/api/daemon/status").json()
    assert body["installed"] is False and body["reachable"] is False and body["state"] == "off"
    platforms = body["downloads"]["platforms"]
    assert {"macos", "windows"} <= set(platforms)
    for assets in platforms.values():
        assert assets["artifact"].startswith("https://") and assets["installer"].startswith("https://")


def test_asking_about_the_daemon_does_not_leave_a_credential_behind(client, tmp_path):
    """⚠️ `daemon.config.load()` MINTS A TOKEN and writes `daemon.json` on first call, and `paths.state_dir()`
    creates the directory. Reaching for either from the engine would mean that opening the status icon on a
    cloud Volume — where no daemon will ever run — silently creates a file whose whole purpose is to hold a
    secret that grants access to somebody's documents. The route reads, and if there is nothing to read it
    says so."""
    client.get("/api/daemon/status")
    assert not (tmp_path / "config" / "daemon").exists(), "the status route created the daemon's state directory"


def test_the_download_points_at_the_newest_release_and_not_a_stale_pin(client):
    """The direct links follow the newest release, which carries a fresh daemon build on every engine tag. A
    pin to `daemon-v<version>` went stale silently: the version number stood still while the daemon's code
    moved, and the screen kept handing out a months-old build under a correct-looking name."""
    body = client.get("/api/daemon/status").json()
    assert re.fullmatch(r"\d+\.\d+\.\d+", body["expected_version"])
    for platform, entry in body["downloads"]["platforms"].items():
        for key in ("artifact", "installer", "checksums"):
            assert "/releases/latest/download/" in entry[key], f"{platform}.{key} is pinned: {entry[key]}"
            assert "daemon-v" not in entry[key]


@pytest.mark.parametrize("agent,expected", [
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "macos"),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "windows"),
])
def test_the_installer_offered_first_is_for_the_visitors_machine(client, agent, expected):
    """From the VISITOR's user-agent, never the engine's own platform: on a cloud account the engine is a Linux
    container, and offering a Linux build to somebody on a Mac is offering them nothing."""
    assert client.get("/api/daemon/status", headers={"User-Agent": agent}).json()["platform"] == expected


# ── the cloud case, said out loud instead of pretended ────────────────────────────────────────────────────

# ── the proxy is not a way around the daemon's own guards ─────────────────────────────────────────────────

@pytest.mark.parametrize("headers", [
    {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "cross-site"},                      # no Origin at all: the header still betrays it
    {"Origin": "https://evil.example"},                    # an old browser that sends no Sec-Fetch-*
])
def test_another_site_cannot_add_a_folder_on_the_users_behalf(client, headers, monkeypatch):
    """⚠️ THE HOLE THE PROXY WOULD OTHERWISE OPEN. The daemon refuses anything that smells of a browser; the
    engine cannot, because its legitimate caller is one. Without CORS a hostile page cannot READ our answer —
    but `grant` is a state change, so it never needs to: fire and forget, and a folder is on the allowlist
    with nothing on screen to show for it.

    `_call` is replaced so that a guard failure cannot reach a real daemon on the machine running the suite."""
    async def _boom(*args, **kwargs):
        raise AssertionError("the request reached the daemon: the cross-origin guard did not fire")
    monkeypatch.setattr(daemon_api, "_call", _boom)
    headers = {**headers, "Host": "testserver"}
    r = client.post("/api/daemon/permissions/grant", json={"path": "/tmp"}, headers=headers)
    assert r.status_code == 403 and r.json()["error"] == "cross_origin"


def test_the_engine_never_proxies_a_file_route():
    """⚠️ A RATCHET, and the single most important line in this file. The daemon spends five guards making
    sure no page can ever read a file through it; proxying `files.read` here would hand that capability to
    every page that can reach the engine, through the engine's own front door and with the engine's own
    credentials. The browser has no use for file contents — the screen shows which folders are granted, not
    what is inside them — and the agent reads files server-side, in-process. If a future change needs a file
    route on this surface, that change needs a threat model, not a test edit."""
    paths = {route.path for route in daemon_api.router.routes}
    # 2026-10-22, threat-modelled: `start` launches the daemon this engine carries (local only, same-origin, no
    # input reaches the command), and `pick` is `grant` with the system's own folder dialog choosing the path —
    # the daemon's boundary applies to it unchanged and it returns the allowlist, never a file's contents.
    # 2026-11-09, threat-modelled (V2-575 P1): `pair` takes no input and returns no secret — over loopback it only
    # answers that nothing needs pairing (`mode: loopback`, `code: None`); like every acting route it refuses a
    # caller that is not on this computer and a cross-site page. 2026-11-09 (P3): on a HOSTED engine it returns a
    # one-time pairing code `{code, expires_at}` from the service the engine reports to — shown to him, single use,
    # minutes long; the same-origin guard still applies (his browser is never on a hosted engine's machine).
    # 2026-11-09, threat-modelled (V2-836): `egress` carries ONE boolean to the daemon's tunnel switch (`{enabled,
    # consent}`) and returns the switch's state — no path, no file, no secret. It acts only from this computer (the
    # same two guards as `grant`); ON reaches the daemon only with the screen's consent, and a hosted engine answers
    # `switch_on_his_computer` without calling anything, so no remote page can switch the tunnel.
    assert paths == {"/api/daemon/status",
                     "/api/daemon/egress",
                     "/api/daemon/pair",
                     "/api/daemon/permissions/grant",
                     "/api/daemon/permissions/revoke",
                     "/api/daemon/permissions/pick",
                     "/api/daemon/start"}, f"the daemon proxy grew a route: {sorted(paths)}"
    source = (ENGINE / "server" / "daemon_api.py").read_text(encoding="utf-8")
    assert "/files/" not in source.split("SAME-ORIGIN")[-1].split('"""', 1)[-1], (
        "the proxy references a daemon file route outside its own docstring"
    )


# ── the build, the installer and the screen agree about the file names ────────────────────────────────────

def _suffixes() -> list[str]:
    workflow = (ENGINE / ".github" / "workflows" / "daemon-artifacts.yml").read_text(encoding="utf-8")
    return re.findall(r"suffix:\s*(\S+)", workflow)


def _published_names() -> set[str]:
    """Every filename the release ends up carrying.

    Built by joining the two halves that decide it — the workflow declares which suffixes exist, and
    `release_names.py` owns the templates each build name is published under — rather than grepping the
    workflow for literals it no longer contains. A test that grepped for a literal would pass just as happily
    against a workflow that produced none of them."""
    spec = importlib.util.spec_from_file_location(
        "daemon_release_names_under_test", ENGINE / "daemon" / "packaging" / "release_names.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    names = set()
    for suffix in _suffixes():
        for _build_name, template in module._RENAMES:
            names.add(template.format(suffix=suffix))
        names.add(f"SHA256SUMS-{suffix}")
    # The architecture-independent scripts, copied once by the workflow's own step.
    workflow = (ENGINE / ".github" / "workflows" / "daemon-artifacts.yml").read_text(encoding="utf-8")
    names |= set(re.findall(r"(zaelar-daemon-(?:un)?install-[\w.-]+)", workflow))
    names |= set(re.findall(r"\b(get\.(?:sh|ps1))\b", workflow))
    return names


def test_the_release_gives_each_platform_its_own_file_names():
    """Both runners used to produce `zaelar-daemon.pyz`, `manifest.json` and `SHA256SUMS` under those exact
    names, and the release job flattens every downloaded artifact into one upload — so one platform's files
    silently overwrote the other's. With three jobs now (Apple Silicon, Intel, Windows) the collision would be
    three-way, which is why the names are generated from the suffix rather than written out."""
    suffixes = _suffixes()
    assert len(set(suffixes)) == len(suffixes), f"two build jobs claim the same suffix: {suffixes}"
    assert {"macos", "macos-x86_64", "windows"} <= set(suffixes), (
        f"a platform people install on is not built: {suffixes}"
    )
    names = _published_names()
    for suffix in suffixes:
        for template in ("zaelar-daemon-{s}", "SHA256SUMS-{s}", "manifest-{s}.json"):
            assert template.format(s=suffix) in names, f"{template.format(s=suffix)} is never produced"


def test_an_intel_mac_is_not_handed_an_apple_silicon_binary():
    """⚠️ A PyInstaller bundle carries a real interpreter compiled for ONE architecture, and `macos-latest` has
    been arm64 since macos-14. Without a second Mac job an Intel user downloaded a file that fails with "bad
    CPU type in executable" — which reads as a corrupt download, not as a wrong build. The bootstrap picks by
    `uname -m`, which is why it can be right where a user-agent cannot."""
    script = (ENGINE / "daemon" / "packaging" / "get.sh").read_text(encoding="utf-8")
    assert "uname -m" in script
    assert "arm64)" in script and "x86_64)" in script
    assert 'x86_64) SUFFIX="macos-x86_64"' in script and 'ASSET="Zaelar-$SUFFIX.zip"' in script


def test_every_asset_the_screen_links_to_is_one_the_release_publishes():
    """The three-way join this node exists for: the API names a file, the workflow produces it, the installer
    accepts it. Any two of those agreeing is not enough."""
    names = _published_names()
    for platform, assets in daemon_api._ASSETS.items():
        for filename in assets.values():
            assert filename in names, f"{platform}: the screen offers {filename} and no release makes it"


# ── the one-line command, which is the path people actually take ──────────────────────────────────────────

@pytest.mark.parametrize("script", ["get.sh", "get.ps1"])
def test_the_bootstrap_the_command_runs_exists_and_asks_for_no_password(script):
    """⚠️ The whole reason the command is the main path: macOS quarantine and the Windows Mark of the Web are
    written by whatever SAVED the file, and `curl`/`Invoke-WebRequest` do not write them. A daemon that arrives
    this way raises no Gatekeeper dialog and no SmartScreen panel, unsigned, with no developer account. That
    property is worth nothing if the script then asks for an administrator password."""
    text = (ENGINE / "daemon" / "packaging" / script).read_text(encoding="utf-8").lower()
    for elevation in ("sudo ", "runas", "-verb runas", "requireadministrator"):
        assert elevation not in text, f"{script} escalates ({elevation.strip()!r})"


@pytest.mark.parametrize("script,hasher", [("get.sh", "shasum -a 256"), ("get.ps1", "Get-FileHash")])
def test_nothing_is_executed_before_its_checksum_is_checked(script, hasher):
    """⚠️ THE ORDER IS THE POINT, not the presence of a hash. Piping a script into a shell is as safe as its
    origin and no safer, so the least this can do is prove the binary that arrived is the binary that was
    built — while it is still an inert blob in a temp directory, BEFORE it is made executable, moved, or handed
    to launchd. A checksum verified after the install would be a comment, not a control.

    What it is NOT is provenance: two files from the same release agreeing catches a corrupt download and an
    altered mirror, and whoever can replace one can replace the other. That needs a signature."""
    text = (ENGINE / "daemon" / "packaging" / script).read_text(encoding="utf-8")
    assert hasher in text, f"{script} never hashes what it downloaded"
    verified_at = text.index(hasher)
    invocation = 'bash "$WORK/install.sh"' if script == "get.sh" else "& $installer"
    ran_at = text.index(invocation)
    assert verified_at < ran_at, f"{script} runs the installer before checking the download"


@pytest.mark.parametrize("script", ["get.sh", "get.ps1"])
def test_the_bootstrap_picks_the_release_by_the_file_it_needs(script):
    """Never `releases/latest` (an engine release, whose daemon build is not published). The daemon tags come from
    `git/matching-refs` — every tag, so none sinks below the first page of the listing — and the listing is the
    fallback for a repository with no daemon release carrying the file (V2-869 §5; the order is node 7.129)."""
    text = (ENGINE / "daemon" / "packaging" / script).read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert "releases/latest/download" not in code, f"{script} builds a URL from the wrong release"
    assert "git/matching-refs/tags/daemon-v" in code, f"{script} does not read every daemon tag"
    assert "per_page=100" in code, f"{script} reads too short a page of releases"


def _releases_json(newest_without_assets: bool = True) -> str:
    """An API page shaped like GitHub's: newest first, an engine release still building (no assets), then
    releases carrying both Mac builds, and no `daemon-v*` tag anywhere on the page."""
    def rel(tag, names):
        return {"tag_name": tag, "assets": [
            {"name": n, "browser_download_url": f"https://github.com/x/y/releases/download/{tag}/{n}"}
            for n in names]}
    both = ["zaelar-daemon-macos-x86_64", "zaelar-daemon-macos", "SHA256SUMS-macos"]
    rels = ([rel("v9.3", [])] if newest_without_assets else []) + [
        rel("v9.2", ["zaelar-daemon-macos-x86_64", "SHA256SUMS-macos-x86_64"]),
        rel("v9.1", both)]
    return json.dumps(rels, indent=2)


@pytest.mark.parametrize("asset,expected", [
    ("zaelar-daemon-macos", "v9.1"),
    ("zaelar-daemon-macos-x86_64", "v9.2"),
])
def test_the_one_liner_resolves_the_newest_release_carrying_its_own_build(tmp_path, asset, expected):
    """Runs the real `resolve_tag` from get.sh against a fake `curl`: it skips the release still building,
    never mistakes the Intel name for the Apple Silicon one, and needs no `daemon-v` tag to exist (the fallback)."""
    import shutil
    import subprocess
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("no bash")
    text = (ENGINE / "daemon" / "packaging" / "get.sh").read_text(encoding="utf-8")
    start = text.index('API="https://api.github.com')
    fn = text[start:text.index("\n}\n", text.index("resolve_tag() {")) + 3]
    (tmp_path / "page.json").write_text(_releases_json(), encoding="utf-8")
    fake = tmp_path / "bin" / "curl"
    fake.parent.mkdir()
    fake.write_text(f'#!/bin/sh\ncat "{tmp_path / "page.json"}"\n', encoding="utf-8")
    fake.chmod(0o755)
    script = f"set -euo pipefail\nREPO=x/y\nASSET={asset}\n{fn}\nresolve_tag\n"
    out = subprocess.run([bash, "-c", script], capture_output=True, text=True, timeout=10,
                         env={"PATH": f"{fake.parent}:/usr/bin:/bin"})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == expected


def test_the_command_the_screen_shows_runs_the_script_the_repo_ships():
    """The fourth joint: the words on screen have to be the file that exists. A command with a typo in its URL
    is indistinguishable, to the user, from a product that does not work."""
    downloads = daemon_api._downloads("0.2.0")["platforms"]
    for platform, entry in downloads.items():
        script = daemon_api._BOOTSTRAP[platform]["script"]
        assert (ENGINE / "daemon" / "packaging" / script).is_file(), f"{script} is offered and does not exist"
        assert script in entry["command"] and entry["bootstrap"].endswith(script)
    assert downloads["macos"]["command"].startswith("curl ")
    assert downloads["windows"]["command"].startswith("irm ")


def test_the_wizard_warns_before_the_download_and_keeps_the_verified_command():
    """The install wizard (INI-056 §4.1) leads with the platform's own download — what a person expects — so the
    warning a browser-saved file raises must be said BEFORE it: each card's sentence follows the release's `signed`
    flag. The terminal command, which raises no dialog and checks the signature, stays an option, rendered in the
    block that shows it (a copy button over an invisible command is a test that passes over a broken screen)."""
    wizard = (ENGINE / "frontend" / "app" / "components" / "daemon" / "wizard.js").read_text(encoding="utf-8")
    assert 'e.signed === true ? "signed" : "unsigned"' in wizard, "the card's sentence no longer follows the release"
    assert re.search(r'h\("code",\s*\{\s*class:\s*"dsx-cmd"\s*\},\s*daemon\.platforms\(\)\[p\]\.command\)', wizard), \
        "the install command is not rendered in the block that shows it"
    cards_at, download_at = wizard.index("const s2 = "), wizard.index("dwz-download")
    assert cards_at < download_at, "the download is offered before the cards that warn about it"


# ── the interface: the icon, the screen, the words ────────────────────────────────────────────────────────

def test_the_icon_is_offered_on_every_engine_once_status_arrives():
    """The icon is offered on every engine, cloud included: on a cloud account it is where the user gets the
    installer for their own computer, and the setup screen's `remote` branch says what it can reach from there.
    Hidden only before the first status, so it never flashes. Same rule on the phone row."""
    service = (ENGINE / "frontend" / "app" / "services" / "daemon.js").read_text(encoding="utf-8")
    offered = service.split("export function isOffered()")[1].split("\n")[0]
    assert "!!status()" in offered and "remote" not in offered, offered
    setup = (ENGINE / "frontend" / "app" / "components" / "DaemonSetup.js").read_text(encoding="utf-8")
    wizard = (ENGINE / "frontend" / "app" / "components" / "daemon" / "wizard.js").read_text(encoding="utf-8")
    assert 's.state === "remote"' in setup and "daemon.remote.limit" in wizard, "the cloud screen no longer explains its limit"
    topbar = (ENGINE / "frontend" / "app" / "components" / "TopBar.js").read_text(encoding="utf-8")
    block = topbar.split('id: "daemonBtn"')[0].rsplit('h("button"', 1)[-1]
    assert "daemon.isOffered()" in block and "is-off" in block, "the icon is no longer gated on the first status"
    sheet = (ENGINE / "frontend" / "mobile" / "app" / "shell" / "DevicesSheet.js").read_text(encoding="utf-8")
    assert "daemon.isOffered()" in sheet.split("daemon.mobile.row")[0].rsplit('h("div"', 1)[-1]
    assert ".daemonBtn.is-off{display:none}" in (ENGINE / "frontend" / "app" / "styles.css").read_text(encoding="utf-8")


def test_the_setup_screen_is_a_registered_surface_and_not_voice_addressable():
    """`system-surfaces.js` is the only source of truth for what the frontend mounts, so a component that is
    not in it is a component that does not exist. `name: null` because the thing behind the icon is an install
    step and a permission grant — both deliberate clicks, neither a sentence anybody says out loud."""
    surfaces = (ENGINE / "frontend" / "app" / "core" / "system-surfaces.js").read_text(encoding="utf-8")
    entry = surfaces.split('id: "daemon-setup"')[1].split("},")[0]
    assert "DaemonSetup" in entry and "name: null" in entry and "aliases: null" in entry


def test_no_label_on_the_daemon_screen_shows_a_raw_key():
    """`t()` returns the KEY when a bundle is missing it, and the key is truthy — so a missing translation does
    not fall back to English, it renders `daemon.folders.revoke` on a button. Both shipped bundles are checked,
    because the Spanish one is the operator's own interface."""
    used = set()
    for name in ("app/components/DaemonSetup.js", "app/components/TopBar.js",
                 "app/components/daemon/cards.js", "app/components/daemon/folders.js",
                 "app/components/daemon/pairing.js", "app/components/daemon/wizard.js",
                 "mobile/app/shell/MenuSheet.js"):
        text = (ENGINE / "frontend" / name).read_text(encoding="utf-8")
        used |= {m for m in re.findall(r't\("([a-z0-9_.]+)"\)', text)
                 if m.startswith("daemon.") or m == "topbar.daemon.title"}
    assert len(used) >= 20, f"only {len(used)} keys found — the scan stopped matching the source"
    for lang in ("en", "es"):
        bundle = json.loads((ENGINE / "i18n" / "genesis" / lang / "ui.json").read_text(encoding="utf-8"))
        missing = sorted(used - set(bundle))
        assert not missing, f"{lang}.json is missing {missing}"


def test_a_self_hoster_is_never_offered_a_download():
    """⚠️ THEY ALREADY HAVE IT. Somebody who cloned the repository has the daemon on their disk as a Python
    package with no dependencies, started by the same launcher that starts the engine — on both platforms.
    Handing them an installer would be telling the owner of the source to go and fetch a copy, and it would put
    a SECOND daemon of a different version on the machine, competing for the same port.

    The download exists for exactly one audience: somebody whose Zaelar runs in the cloud, on a computer that
    is not theirs. So the wizard's step 1 moves on to the options ONLY in its `remote()` branch; the local branch
    ends on «Connect» and the launcher's commands (rendered: `test_the_daemon_screen_is_its_settings.py`)."""
    wizard = (ENGINE / "frontend" / "app" / "components" / "daemon" / "wizard.js").read_text(encoding="utf-8")
    s1 = wizard[wizard.index("const s1 = "):wizard.index("const card = ")]
    remote_branch, local_branch = s1.split("remote()", 1)[1].split(": h(\"div\", { class: \"dwz-local\" }", 1)
    assert "go(2)" in remote_branch and "go(2)" not in local_branch and "go(3)" not in local_branch, \
        "the options are reachable outside the cloud branch — a self-hoster would be offered an installer"
    assert "ctx.localConnect()" in local_branch
    screen = (ENGINE / "frontend" / "app" / "components" / "DaemonSetup.js").read_text(encoding="utf-8")
    local = screen[screen.index("const localConnect = "):screen.index("const ctx = {")]
    assert "SOURCE_COMMANDS" in local, "the self-host branch does not tell them how to start it"


def test_the_command_a_self_hoster_is_given_is_the_launcher_this_repo_ships():
    """The words are translated; the command is not, and must not be — `./zaelar restart` is not a phrase. It
    also has to be a verb the launcher actually has, on both platforms, or the screen sends somebody to a
    terminal to type something that errors."""
    screen = (ENGINE / "frontend" / "app" / "components" / "DaemonSetup.js").read_text(encoding="utf-8")
    block = screen[screen.index("const SOURCE_COMMANDS"):screen.index("export function DaemonSetup")]
    assert "./zaelar restart" in block and "zaelar.ps1 restart" in block
    for launcher in ("zaelar", "zaelar.ps1"):
        text = (ENGINE / launcher).read_text(encoding="utf-8")
        assert "restart" in text, f"{launcher} has no `restart` verb and the screen tells people to use it"
    # And that restart has to start the daemon, or the instruction is a dead end.
    boot = (ENGINE / "scripts" / "zaelar.py").read_text(encoding="utf-8")
    assert '"-m", "daemon"' in boot or "'-m', 'daemon'" in boot, (
        "the cross-platform launcher does not start the daemon, so `restart` would not bring it back"
    )


def test_nothing_user_facing_promises_the_browser_that_is_not_built():
    """⚠️ THE DAEMON DOES NOT OPEN BROWSERS. `files.list/read/search` is the whole of it; the browser hand-off
    that would pass a CAPTCHA on the user's screen is P2, and reaching the cloud agent through it is P3.

    Both launchers announced it anyway — `./zaelar status` printed "files + the browser that passes CAPTCHAs",
    on the one screen somebody reads when something is not working. A status line is not a roadmap: it names
    what is running. This ratchet holds every user-facing surface to the same rule, so the day the browser
    lands it is these strings that have to change, deliberately, rather than a promise that quietly became
    true and was never checked."""
    surfaces = {
        "scripts/zaelar.py": ENGINE / "scripts" / "zaelar.py",
        "scripts/run-livekit.sh": ENGINE / "scripts" / "run-livekit.sh",
        "en.json": ENGINE / "i18n" / "genesis" / "en" / "ui.json",
        "es.json": ENGINE / "i18n" / "genesis" / "es" / "ui.json",
    }
    for label, path in surfaces.items():
        text = path.read_text(encoding="utf-8")
        live = "\n".join(l for l in text.splitlines()
                         if not l.strip().startswith("#") and not l.strip().startswith("//"))
        for claim in ("passes CAPTCHAs", "pasa CAPTCHAs", "local browser", "navegador local"):
            assert claim.lower() not in live.lower(), (
                f"{label} advertises a browser capability the daemon does not have: {claim!r}"
            )
    # And the capability list the engine reports is the list the daemon really serves.
    from server.daemon_api import _ASSETS  # noqa: F401  (import guard: the module loads)
    routes = (ENGINE / "daemon" / "http" / "routes.py").read_text(encoding="utf-8")
    declared = routes.split("CAPABILITIES = ")[1].split("]")[0]
    assert "browser" not in declared, f"the daemon declares a browser capability: {declared}"


def test_the_readme_tells_a_self_hoster_there_is_nothing_to_install():
    """The front door of a public repository. Somebody cloning this has the daemon already, and the README is
    where they find that out — otherwise the 🖥 icon appearing in their interface reads as "another thing to
    set up" rather than "choose your folders". It also has to name the commands that exist: a README pointing
    at `make daemon` when the Makefile has no such target is worse than saying nothing."""
    readme = (ENGINE / "README.md").read_text(encoding="utf-8")
    assert "make daemon" in readme and "python -m daemon" in readme
    assert "nothing to install" in readme.lower()
    makefile = (ENGINE / "Makefile").read_text(encoding="utf-8")
    assert "\ndaemon:" in makefile, "the README promises `make daemon` and the Makefile has no such target"
    # The two properties a reader most needs to judge it, and the one that is easiest to leave out.
    assert "read-only" in readme.lower() and "127.0.0.1" in readme


def test_the_screen_admits_what_it_cannot_do_from_the_cloud():
    """The conservative-documentation rule (the launch scope) applied to a product screen. A cloud user can download
    the daemon today; wiring it to the cloud agent is the relay, which is not built. A download screen that
    implied otherwise would be the fastest possible way to earn "it doesn't work"."""
    for lang in ("en", "es"):
        bundle = json.loads((ENGINE / "i18n" / "genesis" / lang / "ui.json").read_text(encoding="utf-8"))
        limit = bundle["daemon.remote.limit"]
        assert len(limit) > 40 and ("built" in limit or "construyendo" in limit), limit


def test_a_phone_is_told_why_it_cannot_do_this_rather_than_shown_a_dead_control():
    """A desktop daemon is not installed from a phone. The mobile row therefore REPORTS and does not act — but
    omitting it entirely would read as "there is no daemon" instead of "you cannot set it up from here". Since 2026-11-17
    it lives on the Devices page (DevicesSheet.js), one tap from the ☰ page's Devices row."""
    sheet = (ENGINE / "frontend" / "mobile" / "app" / "shell" / "DevicesSheet.js").read_text(encoding="utf-8")
    row = sheet.split("daemon.mobile.row")[0].rsplit("h(\"div\"", 1)[-1]
    assert "zm-row-static" in row, "the mobile daemon row is not the static, non-tappable kind"
    assert "daemon.mobile.hint" in sheet
