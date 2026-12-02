"""The ONE instrument that measures how fast the messaging widget answers his hand (V2-955 M6).

Not a test and not collected by pytest: a wall-clock limit in a test fails by the machine's load. This MEASURES, and a
number over the target is a finding with its side named — never a red.

    cd engine && ./.venv/bin/python -m tests.browser.measure_messaging [--runs 15] [--json out.json]

What it does. The real widget is mounted in a bare page at phone size (375×812) over a store the size of a real
account, built here with invented people. Every act goes through the server's own contract and the real `data`
module, as his hand on the card; the card is painted with the act's OWN answer, as its host does. For each act it
reports the time from his tap (or last key) to the frame in which what he asked for is on screen:

  · median and p90 of `--runs` runs after three discarded warm-ups;
  · the SERVER half of that time, split once more — loading the store, the act, saving it, building the view;
  · whether the paint WAITS for the server's answer, found by measuring again with a fixed latency added to the act's
    road (`ADDED_LATENCY_MS` each way — a declared stand-in for a network, not a measurement of anyone's);
  · the same at 4× CPU throttle (a phone is not this machine) — information, until someone names the phone that counts;
  · the same over a small store, so «scales badly» can be told from «slow at any size».

A scroll through a long thread is reported as its longest frames, not as a tap-to-paint.

It says so when the machine was busy: a fixed piece of work is timed before and after every series, and a series
measured while that drifted is marked `~` (noisy) after two more tries.

Not done by this instrument (said, not hidden): the widget inside its real hosts (the desktop card, the phone's
Deck), where the host's own repaint or re-fetch could add a second paint.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import pathlib
import statistics
import tempfile
import time

ADDED_LATENCY_MS = 80          # each way, on the act's road: a stand-in for a network, declared
THROTTLE = 4                   # the CPU slow-down of the «phone» column
WARMUPS = 3
NOISY = 1.35                   # a series whose calibration drifted more than this is marked noisy
TARGET = {"median": 100, "p90": 150}
SIZES = {"account": dict(chats=500, contacts=2000, thread=500, members=1000),
         "small": dict(chats=30, contacts=60, thread=40, members=20)}
TG, WA = "telegram", "whatsapp"
PERSON, GROUP = "5550001", "-100600000311"

_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>html,body{margin:0;height:100%}#host{width:100%;height:100%}</style></head><body><div id="host"></div></body></html>"""
_BOOT = """async () => {
  const host = document.getElementById('host');
  window.__ctx = {top(){}, openConnector(){}, state: async () => {}, action: async (n, p) => {
    const r = JSON.parse(await window.__act(n, JSON.stringify(p || {})));
    if (window.__second) window.__view().then(v => window.__paint(JSON.parse(v)));   // the desktop's road (`desktop.js`
    else if (r && 'inbox' in r) window.__paint(r);     // `refreshData`): the answer is not painted, the data is read again
    return r; }};
  window.__paint = d => { window.__renders = (window.__renders || 0) + 1; window.render(host, d, window.__ctx); };
  window.__work = () => { const t = performance.now(); let x = 0; for (let i = 0; i < 3e6; i++) x += i % 7; return performance.now() - t; };
  window.__tap = async ([trigger, place, done]) => {            // → [tap → the place he asked for, tap → its content]
    const T = new Function(trigger), P = new Function('return (' + place + ')'), D = new Function('return (' + done + ')');
    await new Promise(r => requestAnimationFrame(r));
    const t0 = performance.now(); let at = -1; window.__renders = 0; T();
    while (performance.now() - t0 < 8000) { await new Promise(r => requestAnimationFrame(r));
      if (at < 0 && P()) at = performance.now() - t0;
      if (D()) return [at < 0 ? performance.now() - t0 : at, performance.now() - t0]; }
    return [at, -1]; };
  window.__scroll = async sel => {
    const box = document.querySelector(sel); if (!box) return null;
    const frames = []; let last = performance.now(); box.scrollTop = box.scrollHeight;
    for (let i = 0; i < 90; i++) { box.scrollTop -= box.clientHeight * 0.6; await new Promise(r => requestAnimationFrame(r));
      const now = performance.now(); frames.push(now - last); last = now; }
    return frames; };
}"""
# The card inside a real host's own repaint road: the host's `refreshData` (the real method, on a host object made by
# hand with only what that method touches), its `ctx.action` as the host writes it (a POST, nothing painted), and the
# engine's two routes answered by the instrument. The store's notice is delivered as the act answers — the engine
# emits it when the act writes. What is NOT real here: the host's chrome around the card, and the notice's own road.
_BOOT_HOST = """async kind => {
  const host = document.getElementById('host');
  const H = kind === 'desktop' ? (await import('/app/widgets/desktop.js')).Desktop : (await import('/mobile/app/shell/Deck.js')).Deck;
  const d = Object.create(H.prototype);
  const w = {body: host, card: host, base: 'mensajeria', _mod: {render: (el, data, ctx) => { window.__renders = (window.__renders || 0) + 1; return window.render(el, data, ctx); }}};
  if (kind === 'desktop') { d.wins = new Map([['mensajeria', w]]); d._applyLiveTitle = () => {}; d._persist = () => {}; }
  else { d.cards = new Map([['mensajeria', w]]); d._applyTitle = () => {}; d._paint = () => {}; }
  window.fetch = async (url, o) => {
    if (String(url).includes('/action')) { const b = JSON.parse(o.body);
      const r = await window.__act(b.action, JSON.stringify(b.payload || {}));
      setTimeout(() => d.refreshData('mensajeria'), 0);
      return {json: async () => JSON.parse(r)}; }
    return {json: async () => JSON.parse(await window.__view())}; };
  w._ctx = window.__ctx = {top(){}, openConnector(){}, state: async () => {}, action: async (name, payload) => { try { return await fetch('/widgets/mensajeria/action', {method: 'POST',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: name, payload: {...(payload || {}), q: ''}})}).then(r => r.json()); } catch (_) { return null; } }};
  window.__paint = data => { w._dataSig = JSON.stringify(data); w._lastData = w._data = data; w._mod.render(host, data, w._ctx); };
}"""
_ROW = "[...document.querySelectorAll('.mxrows .mxrow')].find(r => (r.querySelector('b') || {}).textContent === %r)"


# ── the store, with invented people ─────────────────────────────────────────────────────────────────────────────

def build(size: dict, monkey: contextlib.ExitStack):
    from connectors.messaging import store as msgstore
    from widgets import directory, store as wstore
    from widgets.mensajeria import data
    tmp = tempfile.mkdtemp(prefix="zaelar-measure-")
    wstore.DATA_DIR, wstore._last_hash = tmp, {}
    people = [{"id": f"c{i}", "name": f"w_person {i:04d}", "channels": [{"platform": TG, "handle": f"@w_h{i:04d}", "chatId": ""}]}
              for i in range(size["contacts"])]
    directory._contacts = lambda: people
    db = data.load_db()
    for p in (TG, WA):
        db.setdefault("platforms", {})[p] = {"status": "connected"}
    wstore.save("mensajeria", db)
    now = time.time()
    half = size["chats"] // 2
    for p in (TG, WA):
        rows = [{"chatId": f"{p[0]}{i}", "name": f"w_{'group' if i % 6 == 0 else 'chat'} {p[:2]} {i:03d}",
                 "kind": "group" if i % 6 == 0 else "person", "ts": now - i * 60, "preview": "w_last words", "unread": i % 3}
                for i in range(half)]
        msgstore.add_chats(p, {"chats": rows, "before": None})
    msgstore.add_chats(TG, {"chats": [{"chatId": PERSON, "name": "w_Tavi Roca", "kind": "person", "ts": now + 5, "preview": "hola"},
                                      {"chatId": GROUP, "name": "w_Lighthouse trip", "kind": "group", "ts": now + 4, "preview": "plans"}],
                            "before": None})
    msgstore.add_history(TG, PERSON, [{"id": f"m{i}", "dir": "in" if i % 2 else "out", "from": "w_Tavi Roca",
                                       "body": f"w_message number {i} with a few words in it", "ts": now - (size['thread'] - i) * 30}
                                      for i in range(size["thread"])], name="w_Tavi Roca")
    msgstore.add_history(TG, GROUP, [{"id": f"g{i}", "dir": "in", "from": f"w_person {i % 9:04d}", "body": f"w_group line {i}",
                                      "ts": now - (40 - i) * 30} for i in range(40)], name="w_Lighthouse trip", is_group=True)
    members = [{"id": f"55{i:05d}", "name": f"w_member {i:04d}", "handle": f"w_m{i:04d}", "admin": "owner" if i == 0 else ""}
               for i in range(size["members"])] + [{"id": "5599999", "name": "Me", "admin": "admin", "me": True}]
    msgstore.add_chats(TG, {"chats": [{"chatId": GROUP, "kind": "group", "members": members}], "chatId": GROUP})
    data.view_data()
    return data


# ── the server half, split ──────────────────────────────────────────────────────────────────────────────────────

class Split:
    """Exclusive time per part of one act on the server: the store read, the store written, the view built, the rest."""

    def __init__(self, data):
        from widgets import store as wstore
        self.parts, self._stack = {}, []
        self._wrap(wstore, "load", "load")
        self._wrap(wstore, "save", "save")
        self._wrap(data, "view_data", "view")

    def _wrap(self, mod, name, label):
        real = getattr(mod, name)

        def timed(*a, **k):
            t0 = time.perf_counter()
            self._stack.append(0.0)
            try:
                return real(*a, **k)
            finally:
                inner = self._stack.pop()
                took = time.perf_counter() - t0
                self.parts[label] = self.parts.get(label, 0.0) + (took - inner) * 1000
                if self._stack:
                    self._stack[-1] += took
        setattr(mod, name, timed)

    def act(self, fn):
        self.parts, self._stack = {}, [0.0]
        t0 = time.perf_counter()
        try:
            return fn()
        finally:
            total = (time.perf_counter() - t0) * 1000
            self.parts["act"] = total - sum(v for k, v in self.parts.items())
            self.parts["total"] = total


# ── the acts: how the scene is set, what his hand does, what «on screen» means ──────────────────────────────────

def acts():
    row = lambda name: _ROW % name          # noqa: E731
    open_person = [("open", {"platform": TG, "chatId": PERSON})]
    in_group = [("open", {"platform": TG, "chatId": GROUP})]
    return [
        dict(id="open a conversation, first time on this page (500 messages)", prep=[("close", {})], fresh=True,
             tap=f"{row('w_Tavi Roca')}.click()", place="(document.querySelector('.thdname')||{}).textContent==='w_Tavi Roca'", done="(document.querySelector('.thdname')||{}).textContent==='w_Tavi Roca' && document.querySelectorAll('.mxmsgs .mxb').length>0"),
        dict(id="open that conversation again (the page has seen it)", prep=[("close", {})],
             tap=f"{row('w_Tavi Roca')}.click()", place="(document.querySelector('.thdname')||{}).textContent==='w_Tavi Roca'", done="(document.querySelector('.thdname')||{}).textContent==='w_Tavi Roca' && document.querySelectorAll('.mxmsgs .mxb').length>0"),
        dict(id="open a group", prep=[("close", {})],
             tap=f"{row('w_Lighthouse trip')}.click()", done="(document.querySelector('.thdname')||{}).textContent==='w_Lighthouse trip'"),
        dict(id="back to the list", prep=open_person,
             tap="document.querySelector('.mxback').click()", done="!document.querySelector('.hb-msg.open')"),
        dict(id="switch the list's view (Grupos)", prep=[("close", {}), ("show_view", {"platform": "all", "kind": "all"})],
             tap="[...document.querySelectorAll('.mxtab')].find(t => t.textContent==='Grupos').click()",
             done="(document.querySelector('.mxtab.on')||{}).textContent==='Grupos'"),
        dict(id="send (tap → his bubble, pending)", prep=open_person,
             before="(() => { const b=document.querySelector('.mxpill textarea'); b.value='w_hola '+Math.random(); b.dispatchEvent(new Event('input',{bubbles:true})); })()",
             tap="document.querySelector('.mxgo').click()", done="!!document.querySelector('.mxb.pend, .mxb.out:last-child')", fresh_done=".mxb.out"),
        dict(id="group → Info (header tap)", prep=in_group,
             tap="document.querySelector('.mxhd .t').click()", done="!!document.querySelector('.ginfo')"),
        dict(id="group → Members (1,000)", prep=in_group + [("open", {"tab": "info"})],
             tap="document.querySelector('.gicount').click()", done="document.querySelectorAll('.gmem').length>0"),
        dict(id="search members (last key → rows)", prep=in_group + [("open", {"tab": "members"}), ("open", {"tab": "members", "search": ""})],
             tap="(() => { const i=document.querySelector('.gsearch'); window.__q='member '+window.__pre+((window.__k=(window.__k||0)+1)%9+1); i.value=window.__q; i.dispatchEvent(new Event('input',{bubbles:true})); })()",
             done="((document.querySelector('.ghead')||{}).textContent||'').includes(window.__q)", debounce=250),
        dict(id="pen → «Nuevo chat» (contacts)", prep=[("close", {}), ("show_view", {"new": ""})],
             tap="(document.querySelector('.mxfab') || [...document.querySelectorAll('.mxmark')].find(b => b.title==='Nuevo chat')).click()",
             place="!!document.querySelector('.mxnewhd')", done="!!document.querySelector('.mxnewhd') && document.querySelectorAll('.mxrows .mxrow').length>1"),
        dict(id="search contacts (last key → rows)", prep=[("close", {}), ("show_view", {"new": "chat"}), ("show_view", {"search": ""})],
             tap="(() => { const i=document.querySelector('.mxsearch input'); window.__q='person '+window.__pre+((window.__k=(window.__k||0)+1)%9+1); i.value=window.__q; i.dispatchEvent(new Event('input',{bubbles:true})); })()",
             done="((document.querySelector('.mxsech')||{}).textContent||'').includes(window.__q)", debounce=250),
        dict(id="tick a person in «Nuevo grupo»", prep=[("close", {}), ("show_view", {"new": "group"}), ("show_view", {"search": ""})],
             tap="document.querySelectorAll('.mxrows .mxrow')[3].click()", done="document.querySelectorAll('.mxpickc').length===1",
             after="document.querySelector('.mxpickc') && document.querySelector('.mxpickc').click()"),
        dict(id="open a person with no conversation", prep=[("close", {}), ("show_view", {"new": "chat"}), ("show_view", {"search": ""})],
             tap="document.querySelectorAll('.mxrows .mxrow')[5].click()", place="!!document.querySelector('.hb-msg.open .thdname')", done="!!document.querySelector('.thdname') && !document.querySelector('.mxnewhd')"),
        dict(id="«Ver enlace» → the waiting state", prep=in_group + [("open", {"tab": "info"})],
             tap="[...document.querySelectorAll('.ginfo .gibtn')].find(b => b.textContent==='Ver enlace').click()",
             done="[...document.querySelectorAll('.ginfo .gisub')].some(p => p.textContent.includes('Pidiéndoselo'))", fresh=True, link=True),
    ]


# ── the run ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _stats(xs):
    xs = sorted(x for x in xs if x >= 0)
    if not xs:
        return None
    return {"median": statistics.median(xs), "p90": xs[min(len(xs) - 1, int(round(0.9 * (len(xs) - 1))))], "n": len(xs)}


async def measure(size_name: str, runs: int, lat_runs: int, throttle: bool, only: str = "", host: str = "bare"):
    from playwright.async_api import async_playwright
    from tests.browser import widget_client
    from connectors import exit as door
    from widgets import contract, field_types
    from widgets.messages.outbound import lane
    with contextlib.ExitStack() as stack:
        data = build(SIZES[size_name], stack)
        split = Split(data)
        state = {"latency": 0.0, "server": [], "flying": 0}

        async def act(name, payload):
            payload = json.loads(payload)
            payload.pop("q", None)                   # a host's own key on the road, taken off by the engine's route
            state["flying"] += 1
            try:
                return await _act(name, payload)
            finally:
                state["flying"] -= 1

        async def _act(name, payload):
            if state["latency"]:
                await asyncio.sleep(state["latency"] / 1000)

            def run():
                p = field_types.coerce("mensajeria", name, contract.fold_aliases("mensajeria", name, payload))
                refused = contract.guard("mensajeria", name, p)
                if refused is not None:
                    return refused
                token = lane._lane.set(door.HAND)
                try:
                    return data.apply_action(name, p)
                finally:
                    lane._lane.reset(token)
            out = split.act(run)
            state["server"].append(dict(split.parts))
            if state["latency"]:
                await asyncio.sleep(state["latency"] / 1000)
            return json.dumps(out, default=str)

        results, broken = {}, {}
        async with async_playwright() as pw:
            b = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
            pg = await b.new_page(viewport={"width": 375, "height": 812})

            async def _page(route):
                await route.fulfill(status=200, content_type="text/html", body=_HTML)
            await pg.route("http://zaelar.test/", _page)
            async def boot():
                await pg.goto("http://zaelar.test/")
                await widget_client.mount(pg, "mensajeria")
                await pg.evaluate(_BOOT)
                if host != "bare":
                    await pg.evaluate(_BOOT_HOST, host)
            if host != "bare":                           # the hosts' own modules, as the engine serves them
                from tests.browser import desktop_client

                front = (pathlib.Path(desktop_client.__file__).resolve().parents[2] / "frontend").resolve()

                async def _files(route):
                    url = route.request.url
                    if "/mobile/" not in url:
                        return await route.fulfill(**desktop_client.served(url))
                    f = (front / "mobile" / url.split("/mobile/", 1)[1].split("?")[0]).resolve()
                    if front not in f.parents or not f.is_file():
                        return await route.fulfill(status=404, body="not in frontend/mobile")
                    await route.fulfill(status=200, body=f.read_bytes(), headers={"content-type": "text/javascript" if f.suffix == ".js" else "text/css"})
                await pg.route("http://zaelar.test/app/**", _files)
                await pg.route("http://zaelar.test/mobile/**", _files)
            await pg.goto("http://zaelar.test/")
            await pg.expose_function("__act", act)

            async def view():
                if state["latency"]:
                    await asyncio.sleep(state["latency"] / 1000)
                out = json.dumps(data.view_data(), default=str)
                if state["latency"]:
                    await asyncio.sleep(state["latency"] / 1000)
                return out
            await pg.expose_function("__view", view)
            await boot()
            cdp = await pg.context.new_cdp_session(pg)
            if throttle:
                await cdp.send("Emulation.setCPUThrottlingRate", {"rate": THROTTLE})

            def hand(name, payload):
                token = lane._lane.set(door.HAND)
                try:
                    return data.apply_action(name, payload)
                finally:
                    lane._lane.reset(token)

            async def scene(a):
                while state["flying"]:              # an answer still on its road belongs to the run before: it lands first,
                    await pg.wait_for_timeout(10)   # or it would paint that run's place over this one's
                for name, payload in a["prep"]:
                    hand(name, payload)
                if a.get("link"):                   # the link never asked: the row as before his press
                    from connectors.messaging import link_box
                    link_box._BOX.clear()
                    db = data.load_db()
                    for k in ("linkAskedAt", "linkAsked", "link_at", "has_link"):
                        (db["chat_index"][TG]["rows"][GROUP]).pop(k, None)
                    data.store.save(data.WIDGET_ID, db)
                if a.get("fresh"):                  # a page that holds nothing of before: no conversation seen, no face kept
                    await boot()
                await pg.evaluate("p => { window.__pre = p; }", "0" if size_name == "account" else "000")   # a query that finds rows at this size
                await pg.evaluate("d => window.__paint(JSON.parse(d))", json.dumps(data.view_data(), default=str))
                if a.get("before"):
                    await pg.evaluate(a["before"])
                await pg.wait_for_timeout(30)

            async def series(a, n, latency, second=False):
                state["latency"] = latency
                times, places, server, paints = [], [], [], []
                for i in range(WARMUPS + n):
                    await scene(a)
                    await pg.evaluate("s => { window.__second = s; }", second)
                    state["server"] = []
                    at = -1
                    try:
                        at, ms = await pg.evaluate("a => window.__tap(a)", [a["tap"], a.get("place") or a["done"], a["done"]])
                    except Exception as e:  # noqa: BLE001 — a control that is not there: said for that act, the rest go on
                        seen = await pg.evaluate("() => { const w = document.querySelector('.hb-msg'); const b = document.querySelector('.mxbar');"
                                                 " return (w ? w.className : 'no widget') + ' | bar: ' + (b ? [...b.children].map(c => c.className).join(',') : 'none'); }")
                        broken[a["id"]] = f"run {i - WARMUPS + 1} of {n}{' (+%d ms)' % latency if latency else ''}: {str(e).splitlines()[0][:120]} — on screen: {seen}"
                        ms = -1
                    while state["flying"]:
                        await pg.wait_for_timeout(5)
                    await pg.wait_for_timeout(40 + 3 * int(latency))        # the host's read after the notice lands too
                    drawn = await pg.evaluate("() => window.__renders")
                    if a.get("after"):
                        await pg.evaluate(a["after"])
                    if i >= WARMUPS:
                        times.append(ms - a.get("debounce", 0) if ms >= 0 else ms)
                        places.append(at - a.get("debounce", 0) if at >= 0 else at)
                        paints.append(drawn)
                        tot = {}
                        for part in state["server"]:
                            for k, v in part.items():
                                tot[k] = tot.get(k, 0.0) + v
                        server.append(tot)
                state["latency"] = 0.0
                await scene(a)                          # the last answers land before the road is changed back
                await pg.evaluate("() => { window.__second = false; }")
                return times, places, server, paints

            for a in acts():
                if only and only not in a["id"]:
                    continue
                noisy = True
                for _try in range(3):
                    w0 = await pg.evaluate("() => window.__work()")
                    times, places, server, paints = await series(a, runs, 0.0)
                    w1 = await pg.evaluate("() => window.__work()")
                    noisy = max(w0, w1) / max(1e-6, min(w0, w1)) > NOISY
                    if not noisy:
                        break
                row = {"loopback": _stats(times), "place": _stats(places), "noisy": noisy, "paints": statistics.median(paints) if paints else None,
                       "server": {k: statistics.median([s.get(k, 0.0) for s in server]) for k in ("total", "load", "act", "save", "view")} if server else {}}
                if lat_runs:
                    lt, lp, _s, _p = await series(a, lat_runs, float(ADDED_LATENCY_MS))
                    row["with_latency"], row["place_with_latency"] = _stats(lt), _stats(lp)
                    if host == "bare":                    # the desktop's road emulated; inside a host it is the road itself
                        st, sp, _s, _p = await series(a, lat_runs, float(ADDED_LATENCY_MS), second=True)
                        row["second_read"], row["place_second_read"] = _stats(st), _stats(sp)
                results[a["id"]] = row

            # the widget's own first paint, cold, and an incoming message in the open conversation
            if not only:
                hand("close", {})
                cold = []
                for _ in range(WARMUPS + max(5, runs // 2)):
                    await boot()
                    t0 = time.perf_counter()
                    view = json.dumps(data.view_data(), default=str)
                    srv = (time.perf_counter() - t0) * 1000
                    ms = await pg.evaluate("""async d => { const t0 = performance.now(); window.__paint(JSON.parse(d));
                        await new Promise(r => requestAnimationFrame(r)); await new Promise(r => requestAnimationFrame(r));
                        return performance.now() - t0; }""", view)
                    cold.append((ms + srv, srv))
                results["first paint of the list (cold page)"] = {"loopback": _stats([c[0] for c in cold[WARMUPS:]]), "noisy": False,
                                                                  "server": {"total": statistics.median([c[1] for c in cold[WARMUPS:]]), "view": statistics.median([c[1] for c in cold[WARMUPS:]])}}
                from connectors.messaging import store as msgstore
                hand("open", {"platform": TG, "chatId": PERSON})
                await pg.evaluate("d => window.__paint(JSON.parse(d))", json.dumps(data.view_data(), default=str))
                inc = []
                for i in range(WARMUPS + runs):
                    body = f"w_incoming {i} {time.time()}"
                    t0 = time.perf_counter()
                    msgstore.add_history(TG, PERSON, [{"id": f"in{i}{time.time()}", "dir": "in", "from": "w_Tavi Roca", "body": body, "ts": time.time()}])
                    view = json.dumps(data.view_data(), default=str)
                    srv = (time.perf_counter() - t0) * 1000
                    ms = await pg.evaluate("""async ([d, body]) => { const t0 = performance.now(); window.__paint(JSON.parse(d));
                        while (performance.now() - t0 < 5000) { await new Promise(r => requestAnimationFrame(r));
                          if ([...document.querySelectorAll('.mxmsgs .mxb')].some(b => b.textContent.includes(body))) return performance.now() - t0; }
                        return -1; }""", [view, body])
                    inc.append((ms + srv if ms >= 0 else -1, srv))
                results["an incoming message → its bubble (event → paint)"] = {
                    "loopback": _stats([c[0] for c in inc[WARMUPS:]]), "noisy": False,
                    "server": {"total": statistics.median([c[1] for c in inc[WARMUPS:]])}}
                frames = await pg.evaluate("s => window.__scroll(s)", ".mxmsgs")
                if frames:
                    fs = sorted(frames)
                    results["scroll the thread (frames)"] = {"frames": {"median": statistics.median(fs), "p90": fs[int(0.9 * (len(fs) - 1))],
                                                                         "max": fs[-1], "over_50ms": sum(1 for f in fs if f > 50), "n": len(fs)}}
            await b.close()
        for name, why in broken.items():
            print(f"NOT MEASURED ({size_name}{' ×%d' % THROTTLE if throttle else ''}) — {name}: {why}")
        return results


def table(all_results: dict) -> str:
    """Two moments per act: tap → the PLACE he asked for (the target is on this one) and tap → its CONTENT. With the
    declared latency, twice: the answer painted as it arrives, and the desktop's road (a second read after the act)."""
    base, thr, small = all_results["account"], all_results.get("account ×%d" % THROTTLE, {}), all_results.get("small", {})
    f = lambda s, k="median": "—" if not s else f"{s[k]:.0f}"   # noqa: E731
    L = ADDED_LATENCY_MS
    out = [f"| act | place: median | p90 | content: median | p90 | server (load · act · save · view) | +{L} ms each way: place | content | "
           f"+{L} ms, a second read: place | content | ×{THROTTLE} CPU place | small store place | paints per act | |", "|" + "---|" * 14]
    for name, r in base.items():
        if "frames" in r:
            fr = r["frames"]
            out.append(f"| {name} | frame median {fr['median']:.0f} | p90 {fr['p90']:.0f} | longest {fr['max']:.0f} ms | {fr['over_50ms']} of {fr['n']} over 50 ms | — | — | — | — | — | — | "
                       f"{'longest %.0f' % thr[name]['frames']['max'] if name in thr and 'frames' in thr[name] else '—'} | — | |")
            continue
        s, lo, pl = r.get("server") or {}, r.get("loopback"), r.get("place") or r.get("loopback")
        srv = f"{s.get('total', 0):.0f} ({s.get('load', 0):.0f} · {s.get('act', 0):.0f} · {s.get('save', 0):.0f} · {s.get('view', 0):.0f})" if s else "—"
        pla, sec = r.get("place_with_latency"), r.get("place_second_read")
        miss = pl and (pl["median"] > TARGET["median"] or pl["p90"] > TARGET["p90"])
        far = [w for w, x in (("answer", pla), ("second read", sec)) if x and x["median"] > TARGET["median"]]
        flag = " ".join(x for x in ("OVER" if miss else "", ("place waits: " + ", ".join(far)) if far and not miss else "", "~noisy" if r.get("noisy") else "") if x)
        t, sm = thr.get(name) or {}, small.get(name) or {}
        out.append(f"| {name} | {f(pl)} | {f(pl, 'p90')} | {f(lo)} | {f(lo, 'p90')} | {srv} | {f(pla)} | {f(r.get('with_latency'))} | {f(sec)} | {f(r.get('second_read'))} | "
                   f"{f(t.get('place') or t.get('loopback'))} | {f(sm.get('place') or sm.get('loopback'))} | {'—' if r.get('paints') is None else '%g' % r['paints']} | {flag} |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=15)
    ap.add_argument("--json", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--quick", action="store_true", help="the account store at 1× only")
    ap.add_argument("--host", default="bare", choices=["bare", "desktop", "deck"],
                    help="bare: the card alone, the act's answer painted; desktop / deck: that host's own repaint road")
    args = ap.parse_args()
    out = {"account": asyncio.run(measure("account", args.runs, max(5, args.runs // 2), False, args.only, args.host))}
    if not args.quick:
        out["account ×%d" % THROTTLE] = asyncio.run(measure("account", max(5, args.runs // 2), 0, True, args.only, args.host))
        out["small"] = asyncio.run(measure("small", max(5, args.runs // 2), 0, False, args.only, args.host))
    print(table(out))
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(out, fh, indent=1)


if __name__ == "__main__":
    main()
