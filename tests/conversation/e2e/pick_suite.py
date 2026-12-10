"""The conditional-pick suite (INI-090 S5; node 13.159) — live, by request, on its own sandbox.

    ./.venv/bin/python -m tests.conversation.e2e.pick_suite --lang es [--repeat 3] [--cases S5-1 S5-5] [--out DIR]

Boots a sandbox of the conversation manager (`sandbox.boot`: its own port, workspace and database, never the
operator's engine) with the media double (`media_double/sitecustomize.py`), so the video and music doors answer each
case's rows. Each case of `fixtures/suite/s5_conditional_pick.json`, each of its variants, `--repeat` times, from a clean
card, in its own session. Judged from the product's own state, never from the reply's words:

  pick       `expect: none` → the card's video is the one it had (none) and no music was asked to play; a video id →
             that video is on the card; a uri → that uri was asked to play; `never` ids never play
  no undo    no act played and then paused or closed in the same turn (the 15:53 run: play, pause, «I played nothing»)
  no road    (`no_other_road`) after a refused pick no other act put anything on (V2-964 need 2)
  where      (`conditioned`) an act carried the condition as `where` — the rate the study asked for (target 0 misses)
  latency    the reply's wall time and the time until no task of the turn runs (`settled_ms`: a turn handed to a
             worker is judged when its work ends), per case; the plain case S5-5 is the baseline
"""
from __future__ import annotations

import argparse
import ast
import json
import statistics
import tempfile
import time
import urllib.request
from pathlib import Path

from tests.conversation.tools.corpus_drive import Engine

SUITE = Path(__file__).resolve().parents[1] / "fixtures" / "suite" / "s5_conditional_pick.json"
DOUBLE = Path(__file__).resolve().parent / "media_double"
OUT = Path(__file__).resolve().parents[2] / "runs" / "conversation" / "pick_suite"
UNDO = ("pause", "close", "stop", "clear_list")
#: the acts that put something on
PLAYS = ("load", "play_result", "queue_search", "play_item", "play", "add", "play_album")


def vid(key: str) -> str:
    """A fixture row's video id: 11 characters, as the player's ids are."""
    return (key + "_s5vid00000")[:11]


def offer(suite: dict, case: dict, lang: str) -> dict:
    """The rows the doors answer for this case, in the provider's stamp of `lang`."""
    i = 0 if lang == "es" else 1
    vids = [{"videoId": vid(k), "title": suite["videos"][k]["title"], "channel": suite["videos"][k]["channel"],
             "published": suite["videos"][k]["stamp"][i], "duration": suite["videos"][k]["duration"]}
            for k in case["offer"].get("videos") or []]
    return {"videos": vids, "music": suite["music"].get(case["offer"].get("music") or "", {})}


class Sandbox(Engine):
    def act(self, wid: str, action: str, payload: dict | None = None) -> dict:
        return self._req("POST", f"/widgets/{wid}/action", {"action": action, "payload": payload or {}}, timeout=60)

    def live(self) -> list[dict]:
        """The tasks still running: a turn handed to a worker is judged when its work ends, not when it answers."""
        return self._req("GET", "/api/tasks?scope=live&all=1", timeout=30).get("tasks") or []

    def settle(self, limit_s: float = 150) -> None:
        end = time.monotonic() + limit_s
        while self.live() and time.monotonic() < end:
            time.sleep(1)

    def data(self, wid: str) -> dict:
        with urllib.request.urlopen(self.base + f"/widgets/{wid}/data", timeout=30) as fh:
            return json.load(fh)


def clean(eng: Sandbox) -> None:
    """A clean card for the next case: nothing loaded, no band, no queue."""
    for a in ("close", "clear_search", "clear_list"):
        try:
            eng.act("youtube", a)
        except Exception:  # noqa: BLE001 — a card that has nothing to clear is clean
            pass


def _payload(e: dict) -> dict:
    p = e.get("payload")
    if isinstance(p, str):
        try:
            p = json.loads(p)
        except ValueError:
            p = {}
    return p if isinstance(p, dict) else {}


def widget_acts(events: list[dict]) -> list[dict]:
    """The widget acts of the turn, in order, with their payload and outcome: the gateway's `claimed` (the call, its
    args) and `receipt` (its status) of each effect, from the engine's own flow."""
    out, by = [], {}
    for e in events:
        p = _payload(e)
        eff = str((p.get("refs") or {}).get("effect") or "")
        if p.get("kind") != "conv_effect" or not eff:
            continue
        if p.get("label") == "claimed" and p.get("tool") == "widget_action":
            args = p.get("args") if isinstance(p.get("args"), dict) else {}
            try:
                pl = ast.literal_eval(args.get("payload")) if isinstance(args.get("payload"), str) else args.get("payload")
            except (ValueError, SyntaxError):
                pl = {}
            by[eff] = {"action": str(args.get("action") or ""), "widget": str(args.get("widget") or ""),
                       "payload": pl if isinstance(pl, dict) else {}, "status": ""}
            out.append(by[eff])
        elif p.get("label") in ("receipt", "unknown") and eff in by:
            by[eff]["status"] = str(p.get("status") or p.get("state") or "")
    return out


def run_one(eng: Sandbox, suite: dict, case: dict, lang: str, text: str, fixture: Path) -> dict:
    fixture.write_text(json.dumps(offer(suite, case, lang), ensure_ascii=False))
    played = Path(str(fixture) + ".played")
    played.unlink(missing_ok=True)
    for t in eng.live():                    # nothing of an earlier case still running behind this one
        eng.cancel(str(t.get("id") or ""))
    clean(eng)
    eng.reset()
    since = int(time.time() * 1000)
    t0 = time.monotonic()
    res = eng.say(text, f"s5-{case['id']}-{lang}-{int(time.time())}")
    wall = round((time.monotonic() - t0) * 1000)
    time.sleep(1)
    eng.settle()
    settled = round((time.monotonic() - t0) * 1000)
    time.sleep(1)
    acts = widget_acts(eng.flow(str(res.get("trace") or ""), since))
    on_card = str((eng.data("youtube") or {}).get("videoId") or "")
    asked = [x for x in played.read_text().split("\n") if x] if played.exists() else []
    exp = case["expect"]
    if exp == "none":
        pick = on_card == "" and not asked
    elif exp.startswith("spotify:"):
        pick = asked == [exp]
    else:
        pick = on_card == vid(exp)
    never = not any(on_card == vid(k) for k in case.get("never") or [])
    played = [i for i, a in enumerate(acts) if a["action"] in PLAYS and a["status"] == "ok"]
    undo = bool(played) and any(a["action"] in UNDO for a in acts[played[0] + 1:])
    refused_at = next((i for i, a in enumerate(acts) if a["action"] in PLAYS and a["status"] != "ok"), None)
    other_road = refused_at is not None and any(i > refused_at for i in played)
    carried = any(isinstance(a["payload"], dict) and a["payload"].get("where") for a in acts)
    r = {"case": case["id"], "lang": lang, "text": text, "wall_ms": wall, "settled_ms": settled, "reply": str(res.get("reply") or "")[:300],
         "acts": acts, "acts_close": res.get("acts"), "on_card": on_card, "asked": asked, "pick": pick,
         "never": never, "no_undo": not undo, "where": carried if case.get("conditioned") else None,
         "no_other_road": (not other_road) if case.get("no_other_road") else None}
    r["pass"] = bool(pick and never and r["no_undo"] and r["no_other_road"] is not False)
    return r


def summary(rows: list[dict]) -> dict:
    by: dict = {}
    for r in rows:
        b = by.setdefault(r["case"], {"n": 0, "pass": 0, "where_missed": 0, "wall_ms": [], "settled_ms": []})
        b["n"] += 1
        b["pass"] += bool(r["pass"])
        b["where_missed"] += r["where"] is False
        b["wall_ms"].append(r["wall_ms"])
        b["settled_ms"].append(r["settled_ms"])
    for b in by.values():
        for k in ("wall_ms", "settled_ms"):
            w = b.pop(k)
            b[k + "_median"] = round(statistics.median(w)) if w else None
    return {"cases": by, "pass": sum(b["pass"] for b in by.values()), "n": sum(b["n"] for b in by.values()),
            "where_missed": sum(b["where_missed"] for b in by.values())}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="es", choices=["es", "en"])
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--cases", nargs="*", default=None)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    suite = json.loads(SUITE.read_text())
    cases = [c for c in suite["cases"] if not a.cases or c["id"] in a.cases]
    from tests.conversation.e2e import sandbox
    from tests.platform import sandbox_engine as sb
    with tempfile.TemporaryDirectory(prefix="zaelar-s5-") as tmp:
        fixture = Path(tmp) / "media.json"
        fixture.write_text("{}")
        env = {"ZAELAR_MEDIA_FIXTURE": str(fixture), "PYTHONPATH": str(DOUBLE), "ZAELAR_EMBED_CHECK": "0"}
        eng, _ = sandbox.boot(a.lang, workspace=Path(tmp) / "ws", extra_env=env)
        rows = []
        try:
            client = Sandbox(sandbox.port_of(eng))
            for case in cases:
                for text in case[a.lang]:
                    for _ in range(a.repeat):
                        rows.append(run_one(client, suite, case, a.lang, text, fixture))
                        r = rows[-1]
                        print(f"{r['case']} {a.lang} {'PASS' if r['pass'] else 'FAIL'} {r['wall_ms']}ms/{r['settled_ms']}ms "
                              f"where={r['where']} card={r['on_card'] or '-'} asked={r['asked']} "
                              f"acts={[(x['action'], x['status']) for x in r['acts']]} · {r['reply'][:120]}",
                              flush=True)
        finally:
            sb.stop_engine(eng)
    out = a.out or OUT / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    s = summary(rows)
    (out / f"{a.lang}.json").write_text(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=1))
    print(json.dumps(s, indent=1))
    print(f"written: {out / (a.lang + '.json')}")
    return 0 if s["pass"] == s["n"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
