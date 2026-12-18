"""Regenerate the voice tables the engine ships, from what each provider offers TODAY. One command:

    ./.venv/bin/python scripts/refresh_voice_catalogues.py            # write the tables
    ./.venv/bin/python scripts/refresh_voice_catalogues.py --check    # only say what changed

Run by hand (it needs the providers' keys, from the credential store or the environment); the engine never runs
it — no catalogue is fetched on a voice turn or while a TTS is built. It writes `inworld_voices.json` and
`cartesia_voices.json` in `voice/engine/speech/`, each stamped with the date and the count it measured, and it fails (exit
1, naming them) if a voice the modules curate or pin by hand is no longer offered: that is a decision for a
person, not for a script.

THE CURATION RULES, kept from the tables this replaces:
  · Spanish and English are curated by hand in the modules (`_SHIPPED` of `inworld_voices.py` and
    `cartesia_voices.py`: voices that suit an assistant, with their accent and a measured pin per variant). The
    script checks they still exist and never rewrites them.
  · Every other language carries the provider's whole built-in catalogue for it. Its FIRST row is its default
    voice, so the first row is chosen by rule, never by the provider's list order: the language's established
    default when the provider still offers it (a refresh never changes the voice of someone who did not choose
    one), else the first voice the provider describes as conversational, else the provider's first.
  · Inworld's API says nothing about gender: a voice keeps the gender the previous table gave it, and a new one
    has none (it is offered under «all», never guessed from its name). Cartesia's API gives gender and accent.
  · Cartesia: public, active voices whose accent is NATIVE to the language; the label is the name before « - ».
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE)) if str(ENGINE) not in sys.path else None
HERE = ENGINE / "voice" / "engine" / "speech"
CURATED = ("es", "en")
_TIMEOUT_S = 30


def _key(name: str) -> str:
    from config import credentials   # the store wins over the environment, as in the engine
    return (credentials.get(name) or os.getenv(name) or "").strip()


def _get(url: str, headers: dict) -> dict:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=_TIMEOUT_S) as r:   # noqa: S310 — fixed provider hosts
        return json.loads(r.read().decode("utf-8"))


def _first(rows: list, keep: str, conversational) -> list:
    """`rows` with the default moved first by the rule in the module docstring."""
    ids = [r[0] for r in rows]
    if keep in ids:
        lead = ids.index(keep)
    else:
        lead = next((i for i, r in enumerate(rows) if conversational(r)), 0)
    return [rows[lead], *rows[:lead], *rows[lead + 1:]] if rows else rows


# ── Inworld ──────────────────────────────────────────────────────────────────────────────────────────────────
def inworld(today: str) -> tuple[dict, list[str]]:
    key = _key("INWORLD_API_KEY")
    auth = key if key.lower().startswith("basic ") else f"Basic {key}"
    if not key:
        raise SystemExit("INWORLD_API_KEY is not set")
    live = [v for v in _get("https://api.inworld.ai/tts/v1/voices", {"Authorization": auth})["voices"]
            if not v.get("isCustom")]
    path = HERE / "inworld_voices.json"
    old = json.loads(path.read_text(encoding="utf-8"))["voices"]
    gender, first = {}, {}
    for lang, row in old.items():
        words = [w.split("/") for w in row.split()]
        first[lang] = words[0][0] if words else ""
        gender.update({(lang, n): g for n, g in words})
    from voice.engine.speech import inworld_voices as iw
    for lang, rows in iw._SHIPPED.items():
        gender.update({(lang, r[0]): r[1] for r in rows})

    by_lang: dict[str, list] = {}
    tags: dict[str, list] = {}
    for v in live:
        tags[v["voiceId"]] = [t.lower() for t in v.get("tags") or []]
        for lang in v.get("languages") or []:
            by_lang.setdefault(lang.lower(), []).append((v["voiceId"], gender.get((lang.lower(), v["voiceId"]), "")))
    out = {}
    for lang in sorted(by_lang):
        if lang in CURATED:
            continue
        rows = _first(by_lang[lang], first.get(lang, ""), lambda r: "conversational" in tags.get(r[0], []))
        out[lang] = " ".join(f"{n}/{g}" for n, g in rows)

    offered = {(lang, n) for lang, rows in by_lang.items() for n, _ in rows}
    gone = [f"inworld {lang}:{r[0]}" for lang in CURATED for r in iw._SHIPPED.get(lang, ())
            if (lang, r[0]) not in offered]
    gone += [f"inworld pin {k}:{n}" for k, n in iw._PINNED.items() if (k.split("-")[0], n) not in offered]
    doc = {"measured": f"{today} GET /tts/v1/voices: {len(live)} voices, {len(by_lang)} languages",
           "voices": out}
    return doc, gone


# ── Cartesia ─────────────────────────────────────────────────────────────────────────────────────────────────
def _cartesia_all(headers: dict) -> list:
    """Every voice, language by language (one unfiltered listing stops short of the whole catalogue)."""
    def pages(extra: str) -> list:
        got, after = [], ""
        while True:
            q = f"limit=100{extra}" + (f"&starting_after={urllib.parse.quote(after)}" if after else "")
            d = _get(f"https://api.cartesia.ai/voices?{q}", headers)
            got += d.get("data") or []
            if not d.get("has_more") or not d.get("data"):
                return got
            after = d["data"][-1]["id"]
    seen = {v["id"]: v for v in pages("")}
    for lang in sorted({v.get("language") for v in seen.values() if v.get("language")}):
        seen.update({v["id"]: v for v in pages(f"&language={urllib.parse.quote(lang)}")})
    return list(seen.values())


_GENDER = {"masculine": "m", "feminine": "f"}


def cartesia(today: str) -> tuple[dict, list[str]]:
    key = _key("CARTESIA_API_KEY")
    if not key:
        raise SystemExit("CARTESIA_API_KEY is not set")
    every = _cartesia_all({"X-API-Key": key, "Cartesia-Version": "2025-04-16"})
    live = [v for v in every if v.get("is_public") and (v.get("status") or "active") == "active"]
    path = HERE / "cartesia_voices.json"
    old = json.loads(path.read_text(encoding="utf-8"))["voices"] if path.exists() else {}
    by_lang: dict[str, list] = {}
    desc: dict[str, str] = {}
    for v in live:
        lang = (v.get("language") or "").lower()
        native = next((a for a in v.get("accents") or [] if a.get("is_native")
                       and (a.get("locale") or "").lower().split("-")[0] == lang), None)
        if not lang or native is None:
            continue
        desc[v["id"]] = (v.get("description") or "").lower()
        label = (v.get("name") or "").split(" - ")[0].strip() or v["id"]
        by_lang.setdefault(lang, []).append((v["id"], label, _GENDER.get(v.get("gender") or "", ""),
                                             (native.get("accent") or "").replace("-", " ")))
    out = {}
    for lang in sorted(by_lang):
        if lang in CURATED:
            continue
        keep = (old.get(lang) or [[""]])[0][0]
        rows = _first(by_lang[lang], keep, lambda r: "conversation" in desc.get(r[0], ""))
        out[lang] = [list(r) for r in rows]

    from voice.engine.speech import cartesia_voices as ca
    offered = {v["id"] for v in live}
    gone = [f"cartesia {lang}:{r[1]}" for lang in CURATED for r in ca._SHIPPED.get(lang, ()) if r[0] not in offered]
    gone += [f"cartesia pin {k}" for k, vid in ca._PINNED.items() if vid not in offered]
    doc = {"measured": f"{today} GET /voices: {len(live)} public voices, {len(by_lang)} languages with a native one",
           "voices": out}
    return doc, gone


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])   # -OO strips the docstring: an empty description then
    ap.add_argument("--check", action="store_true", help="say what would change; write nothing")
    args = ap.parse_args(argv)
    today = _dt.date.today().isoformat()
    missing = []
    for name, build in (("inworld_voices.json", inworld), ("cartesia_voices.json", cartesia)):
        doc, gone = build(today)
        missing += gone
        path = HERE / name
        before = json.loads(path.read_text(encoding="utf-8"))["voices"] if path.exists() else {}
        added = sorted(set(doc["voices"]) - set(before))
        print(f"{name}: {doc['measured']}; languages {len(before)} → {len(doc['voices'])}"
              + (f" (new: {' '.join(added)})" if added else ""))
        if not args.check:
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if missing:
        print("no longer offered by the provider — curate by hand:", ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
