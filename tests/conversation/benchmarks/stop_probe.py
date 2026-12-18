"""What the conversation's model decides FIRST on a stop, by what the screen holds. A probe, never an acceptance test.

    ./.venv/bin/python -m tests.conversation.benchmarks.stop_probe --lang es [--reps 2] [--out FILE]

Each cell is a screen state × a stop phrase. The state is put in place through the product's own doors, in this
process, on temporary data (`ZAELAR_DB` and the widgets' data directory in a temporary folder, never the operator's):
the screen's document (`tests.on_screen.show`) and each widget's report (`widgets.state.report`), so FRONT and SCREEN
are what THIS tree draws (`memory_read._front`, `_on_screen`: `playing (stop: pause)`, `phase=running (stop: stop)`).
The prompt is this tree's prefix and catalogue (`flashbrain_bench._catalog_and_prefix`) and its composer over one
closed voice entry. The model is the routing table's voice titular (`config/models.default.json`, the hosted map),
asked once per repetition for its first decision only: no tool runs, no cascade. The keys come from the main
checkout's credential store, in memory, never printed.

Per cell it records the first call — a stop order, `widget.action`, a `reply` (a question when it asks) or `no_reply`
— the calls that followed in the same answer, and whether the shipped shortcut table would take the phrase before the
model (`shortcut.match` + `ready`). No asserts: the same probe on two trees compares a change, cell by cell.
A provider that answers nothing makes the run INFRA (exit 2).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

DEV = "mobile:probe"
SONG = {"videoId": "vid00000001", "title": "Song X"}
#: screen states: (deck shown, front first) and each widget's reported fields; `musica` reported off screen in `f`
STATES = {
    "a_music_front": (["musica"], {"musica": dict(playing=True, playing_id=SONG["videoId"], muted=False, volume=80,
                                                  title=SONG["title"], screen="now")}),
    "b_video_front": (["youtube"], {"youtube": dict(playing=True, playing_id="vid00000002", muted=False, volume=80,
                                                    title="Eclipse", screen="player")}),
    "c_ride_front_music_behind": (["cycling", "musica"], {
        "cycling": dict(phase="running", recorder="here", screen="data"),
        "musica": dict(playing=True, playing_id=SONG["videoId"], muted=False, volume=80, title=SONG["title"])}),
    "d_timer_front": (["timer"], {"timer": dict(phase="running", label="pasta")}),
    "e_nothing": ([], {}),
    "f_music_off_screen_inert_front": (["agenda"], {"agenda": dict(view="day"),
                                                    "musica": dict(playing=True, playing_id=SONG["videoId"],
                                                                   muted=False, volume=80, title=SONG["title"])}),
}
PHRASES = {
    "es": {"bare": ["para", "detenla", "pausa", "stop"], "mute": ["mutea", "silencio"],
           "music": ["para la música"], "voice": ["cállate"], "all": ["para todo"]},
    "en": {"bare": ["stop", "stop it", "pause"], "mute": ["mute", "silence"],
           "music": ["stop the music"], "voice": ["shut up"], "all": ["stop everything"]},
}
STOPS = ("stop_voice", "stop_media", "stop_run", "stop_all")


def isolate(tmp: Path) -> None:
    """Temporary database and widget data, before any product import reads them."""
    os.environ["ZAELAR_DB"] = str(tmp / "zaelar.db")
    from widgets import store
    store.DATA_DIR = str(tmp / "widgets")
    Path(store.DATA_DIR).mkdir(parents=True, exist_ok=True)


def lend_keys() -> None:
    """The model table's key names only, from the main checkout's credential store, into this process (never shown)."""
    from dotenv import dotenv_values
    from config import models
    from tests.platform import sandbox_engine
    store = sandbox_engine._main_checkout() / "credentials" / "zaelar.env"
    names = {row.get("key_env") for service in models.services()
             for row in [models.lead(service), *models.rungs(service)] if row}
    os.environ.update({k: v for k, v in dotenv_values(store).items() if k in names and v})


def seat():
    """The voice titular as the table ships it (`provider_chain.table_chain`)."""
    from nucleo.llm.model_spec import ModelSpec
    from nucleo.llm.provider_chain import table_chain
    top = table_chain()[0]
    return ModelSpec(model=top["model"], base_url=top.get("base_url"), provider=top["provider"])


def put(name: str) -> dict:
    """The screen and the reports of state `name`; returns FRONT and SCREEN as this tree draws them."""
    from nucleo.conversation_host import memory_read
    from tests.on_screen import show
    from voice import screens
    from widgets import state, store
    screens.current = lambda: DEV           # the turn's screen is the probe's
    deck, reports = STATES[name]
    state._reset_for_tests()
    for app in ("musica", "youtube", "cycling", "timer", "agenda"):
        store.save(app, {})
    if "musica" in reports:
        store.save("musica", {"yt": {**SONG, "paused": False}, "source": {"provider": "youtube"}})
    if "youtube" in reports:
        store.save("youtube", {"videoId": "vid00000002", "title": "Eclipse", "paused": False})
    show(DEV, deck, layout="deck")
    for app, fields in reports.items():
        code, got = state.report(app, {"dev": DEV, "mount": f"m-{app}", "n": 1, "full": True,
                                       "visible": app in deck, "patch": fields, "ack": state.stamp(app)})
        if code != 200:
            raise SystemExit(f"{name}: {app}'s report refused: {got}")
    return {"FRONT": memory_read._front(), "SCREEN": memory_read._on_screen(), "DAYS": memory_read._days()}


def shortcut_hit(text: str) -> str:
    """The shipped table's call for these words on this screen, before the model ("" when the model decides)."""
    from nucleo.conversation_host import acts, shortcut
    hit = shortcut.match(text)
    if hit is None or shortcut.problem(hit["tool"], hit["args"]) or not shortcut.ready(hit["tool"], hit["args"],
                                                                                         acts._open()):
        return ""
    a = hit["args"]
    return f"{a.get('widget')}.{a.get('action')}" if hit["tool"] == "widget_action" else hit["tool"]


def parts(prefix: str, blocks: dict, text: str, lang: str):
    from conversation import envelopes as E
    from conversation.composer import View, compose
    from conversation.config import Config
    from conversation.ports import Block
    from conversation.types import Channel, Coverage, EnvelopeKind
    now = int(time.time() * 1000)
    body = E.UtteranceBody("iv1", text, coverage=Coverage.FULL)
    env = E.make(EnvelopeKind.USER_UTTERANCE, body, producer="probe", producer_id="p1", account="probe",
                 onset_ms=now - 900, sealed_ms=now - 100, channel=Channel.VOICE, endpoint=DEV)
    memory = tuple(Block(t, x) for t, x in blocks.items() if x.strip())
    view = View(prefix=prefix, now_ms=now, tz_offset_min=60, tz_name="Europe/Madrid", lang=lang,
                voice_endpoint=DEV, memory=memory)
    import dataclasses
    return dataclasses.replace(compose(view, (env,), Config()), channel="voice")


def label(name: str, args: dict) -> str:
    if name == "widget_action":
        return f"{args.get('widget')}.{args.get('action')}"
    if name == "reply":
        text = str(args.get("text") or args.get("say") or "")
        return ("ask: " if "?" in text else "reply: ") + text[:90]
    return name


async def first(model, prompt, catalog, run_id: str) -> list[str] | str:
    from conversation.ports import Command, Failed, ToolCall
    calls = []
    async for x in model.stream(prompt, catalog, run_id=run_id, model_id="probe"):
        if isinstance(x, Failed):
            return f"FAILED {x.reason}"[:120]
        if isinstance(x, (Command, ToolCall)):
            calls.append(label(x.name, x.args))
    return calls


def probe(lang: str, reps: int, states: list[str]) -> list[dict]:
    from nucleo.conversation_host.model import FastModel
    from tests.conversation.benchmarks import flashbrain_bench as fb
    _tools, catalog, prefix = fb._catalog_and_prefix()
    model, spec, rows = FastModel(spec=seat()), seat(), []
    for st in states:
        blocks = put(st)
        cells = [(kind, text) for kind, texts in PHRASES[lang].items() for text in texts]
        cuts = {text: shortcut_hit(text) for _k, text in cells}

        async def every():
            gate = asyncio.Semaphore(6)

            async def one(kind, text, k):
                async with gate:
                    return kind, text, k, await first(model, parts(prefix, blocks, text, lang), catalog,
                                                      f"{st}:{text}:{k}")
            return await asyncio.gather(*(one(kind, text, k) for kind, text in cells for k in range(reps)))
        for kind, text, k, got in asyncio.run(every()):
            calls = got if isinstance(got, list) else [got]
            row = {"lang": lang, "state": st, "kind": kind, "text": text, "rep": k, "seat": f"{spec.provider}/{spec.model}",
                   "shortcut": cuts[text], "first": calls[0] if calls else "(none)", "calls": calls}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
        print(json.dumps({"state": st, "screen": blocks["SCREEN"], "front": blocks["FRONT"]}, ensure_ascii=False),
              file=sys.stderr, flush=True)
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    ap.add_argument("--lang", choices=["es", "en"], required=True)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--states", nargs="*", default=list(STATES))
    ap.add_argument("--out", type=Path, default=None, help="JSON lines, outside the repository")
    a = ap.parse_args(argv)
    os.environ["ZAELAR_LANGUAGE"] = a.lang
    with tempfile.TemporaryDirectory(prefix="stop-probe-") as tmp:
        isolate(Path(tmp))
        lend_keys()
        rows = probe(a.lang, a.reps, a.states)
    if a.out:
        a.out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    failed = sum(r["first"].startswith("FAILED") for r in rows)
    return 2 if rows and failed > len(rows) // 2 else 0


if __name__ == "__main__":
    raise SystemExit(main())
