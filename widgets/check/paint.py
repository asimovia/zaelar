"""widgets/check/paint.py — level 3: the widget PAINTED, at the three sizes it lives at.

The folder's real `widget.js` is mounted with what its `view_data()` answered, inside the phone's card box
(390), a card of its declared `size`, and a maximized card (1400). Every request the page makes is answered
from disk — the folder under check, the frontend's stylesheets — so no engine is driven and nothing leaves.
For each size: no error on the page, nothing pushing the card sideways or escaping it, no text under the size
and contrast floors, and on the phone no control too small to tap. One screenshot per size goes to `shots`,
with the `state` the widget said it painted.

A machine with no browser answers `unchecked`, never `pass`.
"""
from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import threading

from widgets import paths
from widgets.check import level
from widgets.check import paint_js as js
from widgets.client_files import SHARED_CLIENT_MODULES

_ENGINE = os.path.dirname(paths.BUILTIN_ROOT)
PHONE = ("phone", 390, 844)
MAXIMIZED = ("maximized", 1400, 900)
_CARD_DEFAULT = (420, 320)

_HEAD = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<link rel="stylesheet" href="/f/app/core/palette.css">
<link rel="stylesheet" href="/f/app/styles.css">
"""
_PHONE_PAGE = _HEAD + """<link rel="stylesheet" href="/f/mobile/app/styles.css">
<style>html,body{margin:0;padding:0;background:var(--hb-bg,#fff);color:var(--hb-ink,#0d1622);
  font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial}</style>
<style id="deck-css">%s</style>
<div class="zm-card live"><div class="zm-scroll"><div id="host"></div></div></div>
"""
# `#host` gets no width of its own: an id rule would out-rank the widget's class rule and hide a capped root.
_CARD_PAGE = _HEAD + """<style>html,body{margin:0;padding:0;background:var(--hb-bg,#fff);color:var(--hb-ink,#0d1622);
  font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial}
#card{width:100vw;height:100vh;overflow:auto}</style>
<div id="card"><div id="host"></div></div>
"""

_MOUNT = """async ([wid, data, words]) => {
  const host = document.getElementById('host');
  window.__said = [];
  const none = async () => ({});
  const device = async () => ({ details: async () => ({ sensors: {} }), activity: async () => ({ error: 'no_sensors' }),
    heartRateStraps: async () => ({ straps: [] }), watchLocation: async () => ({ error: 'no_sensors' }) });
  const ctx = { action: none, connect: none, upload: none, voiceHold: none, cancelLater: none, device,
    state: (patch, o) => { window.__said.push(patch); return Promise.resolve({}); },
    t: (key, params) => { let s = words[key] ?? key;       // the host's own lookup: English, then the key
      for (const k in (params || {})) s = s.split('{' + k + '}').join(String(params[k]));
      return s; }, lang: 'en',
    close: () => {}, top: () => {}, scroll: () => {}, openConnector: () => {}, running: true };
  try {
    const mod = await import(`/widgets/${wid}/widget.js`);
    await mod.render(host, data, ctx);
  } catch (e) { return String(e && e.message || e); }
  return '';
}"""


class NoBrowser(RuntimeError):
    """This machine cannot open a browser for the check — said as `unchecked`, with why."""


def deck_css() -> str:
    """The phone card's REAL stylesheet, lifted out of Deck.js (it injects it from a template literal)."""
    src = open(os.path.join(_ENGINE, "frontend", "mobile", "app", "shell", "Deck.js"), encoding="utf-8").read()
    i = src.index("s.textContent = `") + len("s.textContent = `")
    return src[i:src.index("`;", i)]


def words() -> dict:
    """The English UI strings a widget may ask the host for (`ctx.t`): the bundle's `widgets.*` keys."""
    bundle = json.load(open(os.path.join(_ENGINE, "i18n", "genesis", "en", "ui.json"), encoding="utf-8"))
    return {k: v for k, v in bundle.items() if k.startswith("widgets.")}


def sizes(folder: str) -> list[tuple]:
    try:
        size = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8")).get("size") or {}
    except Exception:  # noqa: BLE001
        size = {}
    card = ("card", int(size.get("w") or _CARD_DEFAULT[0]), int(size.get("h") or _CARD_DEFAULT[1]))
    return [PHONE, card, MAXIMIZED]


def file_for(path: str, folder: str, wid: str) -> str:
    """The file on disk a page path names, or "": the folder under check, another widget, the frontend."""
    if path.startswith("f/"):
        return os.path.join(_ENGINE, "frontend", path[2:])
    if path.startswith(f"widgets/{wid}/"):
        return os.path.join(folder, path[len(f"widgets/{wid}/"):])
    if path.startswith("widgets/") or "/" + path in SHARED_CLIENT_MODULES:
        return os.path.join(_ENGINE, path)
    return ""


async def _open(pw):
    try:
        from nucleo import remote_browser
        if remote_browser.is_remote():
            return await remote_browser.connect(pw)
        return await pw.chromium.launch()
    except Exception as e:  # noqa: BLE001
        from nucleo.errors import brief
        raise NoBrowser(f"no browser on this machine ({brief(e)[:160]})") from e


def _judge(name: str, threw: str, errors: list, box: dict, words: list) -> list[str]:
    if threw:
        return [f"{name}: render() threw — {threw[:200]}"]
    out = [f"{name}: error on the page — {e[:200]}" for e in errors[:3]]
    if not (box["painted"] and box["html"] > 0):
        return out + [f"{name}: nothing was painted"]
    if box["over"] > 1:
        out.append(f"{name}: the card scrolls sideways by {box['over']}px — {json.dumps(box['escapees'])[:240]}")
    elif box["nEscapees"]:
        out.append(f"{name}: {box['nEscapees']} element(s) escape the card — {json.dumps(box['escapees'])[:240]}")
    if name == PHONE[0]:
        if box["nSmall"]:
            out.append(f"{name}: {box['nSmall']} control(s) under {js.MIN_TAP}px — {json.dumps(box['small'])[:240]}")
        if box["tinyInputs"]:
            out.append(f"{name}: inputs under {js.MIN_INPUT_FONT}px (iOS zooms below that) — {json.dumps(box['tinyInputs'])[:200]}")
    small = [w["what"] for w in words if w["size"] < js.SIZE_FLOOR]
    faint = [f"{w['what']} {w['ratio']}:1" for w in words if w["ratio"] < w["floor"]]
    if small:
        out.append(f"{name}: text under {js.SIZE_FLOOR:g}px — {'; '.join(small[:4])}")
    if faint:
        out.append(f"{name}: text under its contrast floor — {'; '.join(faint[:4])}")
    return out


async def _one(browser, folder: str, wid: str, view: dict, size: tuple, shots: str) -> tuple[list, dict]:
    name, w, h = size
    phone = name == PHONE[0]
    ctx = await browser.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone,
                                    device_scale_factor=2 if phone else 1)
    try:
        page = await ctx.new_page()

        async def route(r):
            path = r.request.url.split("://", 1)[1].split("/", 1)[1].split("?")[0]
            if path in ("page", ""):
                body = _PHONE_PAGE % deck_css() if phone else _CARD_PAGE
                return await r.fulfill(status=200, body=body, headers={"content-type": "text/html; charset=utf-8"})
            fp = file_for(path, folder, wid)
            if not fp or not os.path.isfile(fp):
                return await r.fulfill(status=404, body="")
            with open(fp, "rb") as fh:
                await r.fulfill(status=200, body=fh.read(),
                                headers={"content-type": mimetypes.guess_type(fp)[0] or "text/plain"})

        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.route("**/*", route)
        await page.goto("http://widgets.test/page", wait_until="load")
        threw = await page.evaluate(_MOUNT, [wid, view, words()])
        await page.wait_for_timeout(250)                 # a widget that defers its first paint gets a beat
        host = await page.query_selector("#host")
        box = {} if threw else await page.evaluate(js.MEASURE % {"MIN_TAP": js.MIN_TAP, "MIN_INPUT_FONT": js.MIN_INPUT_FONT}, host)
        texts = [] if threw else await page.evaluate(js.AUDIT, host)
        shot = os.path.join(shots, f"{wid}-{name}.png")
        await page.screenshot(path=shot)
        said = await page.evaluate("() => window.__said || []")
        text = await page.evaluate("() => document.getElementById('host').innerText")
        return _judge(name, threw, errors, box, texts), {"size": [w, h], "shot": shot, "text": text,
                                                         "state": said[-1] if said else None}
    finally:
        await ctx.close()


async def _paint(folder: str, wid: str, view: dict, shots: str) -> tuple[list, dict]:
    try:
        from playwright.async_api import async_playwright
    except Exception as e:  # noqa: BLE001
        raise NoBrowser("no browser library on this machine") from e
    problems, evidence = [], {}
    async with async_playwright() as pw:
        browser = await _open(pw)
        try:
            for size in sizes(folder):                    # one at a time: a 2 GB machine holds one page, not three
                bad, seen = await _one(browser, folder, wid, view, size, shots)
                problems += bad
                evidence[size[0]] = seen
        finally:
            await browser.close()
    return problems, evidence


def paint(folder: str, wid: str, view: dict, shots: str) -> tuple[list, dict]:
    """(problems, evidence per size). On its own thread: a caller inside a running loop can still ask."""
    os.makedirs(shots, exist_ok=True)
    got: dict = {}

    def work():
        try:
            got["ok"] = asyncio.run(_paint(folder, wid, view, shots))
        except BaseException as e:  # noqa: BLE001 — handed to the caller's thread
            got["err"] = e

    t = threading.Thread(target=work, name="widget-paint", daemon=True)
    t.start()
    t.join()
    if "err" in got:
        raise got["err"]
    return got["ok"]


def shots_dir(wid: str) -> str:
    """Where a check that was given no folder keeps its screenshots: ONE folder per widget, emptied by the next
    check of it — the evidence of the last run stays readable and nothing piles up."""
    import shutil
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "zaelar-widget-check", wid)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def run(folder: str, wid: str, seen: dict) -> dict:
    shots = seen["shots"] = seen.get("shots") or shots_dir(wid)
    try:
        problems, evidence = paint(folder, wid, seen.get("view") or {}, shots)
    except NoBrowser as e:
        seen["no_browser"] = str(e)
        return level(3, "paint", unchecked=[str(e)])
    seen["painted"] = {name: {"text": got.pop("text"), "state": got["state"]} for name, got in evidence.items()}
    return level(3, "paint", problems, evidence=evidence)
