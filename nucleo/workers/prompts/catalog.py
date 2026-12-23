"""The worker's TWO-LAYER catalogue (V2-851 §5, F3): the headline of what exists in the brief, a family's full set on
request through the bridge (`python -m nucleo.cli.bridge catalog <family>`).

Measured before this (F0 §15e): the first request of a worker was ≈46k chars, 64 % of it the brief, every family of
every capability written out whatever the task — the browser method to a worker writing a document, the trusted
sites to one sending a message. Model time is 70-90 % of a worker's wall, and its first request is the slowest.
Same rule as V2-526's for the voice turn: a catalogue never costs prompt in full — one or two lines per family, the
rest when the task's checkpoint 4 needs it.

A family's full text REUSES what already existed (the browser's blocks in `prompts/web.py`, the network's step 0,
the site catalogue, the library and third-party blocks, `cli.widget`'s manifest reads, the bridge's `decide` hint);
the headlines and the few short texts that had no home are words of the `voice` pack (`worker_brief.*`).
"""
from __future__ import annotations

import re
from typing import Callable

#: A worker's first message may cost this many chars (V2-851 §5). Measured 2026-11-05 on the composer, es+en, no memory
#: and no conversation: hotel errand 16.3k WITH a full research brief (the largest sample; 24.8k before WITHOUT one,
#: ≈31.9k with it), document 10.2k (27.2k before), message 9.0k (26.0k before). The research brief is the hotel's own
#: family and rides in full — that, plus room for his memory, is the 0.2k over the battery's provisional 16k. A brief
#: over it is a defect: raise it only with a declared mechanism beside it. C11 reads this number on the live
#: `worker_start.prompt_chars`.
PROMPT_CEILING_CHARS = 16_807   # +3 2026-12-19 measured on the longest weekday («Wednesday» in `_today_block`), the tests'
# fixed day: the worst day of the week, measured; +4 2026-12-18 measured: the results widget names its row by id in its manifest (#809); +250 2026-12-06 INI-083 H7b: the DAYS list (8 days with their code) reaches the worker that
# writes a day field in the one form the brain's door takes (`context._today_block`), hotel at 16,748; +50 2026-11-17: «app» → «widget» in the worker prompts put hotel-en at 16,501



#: How much of a card's `whenToUse` its line in the widgets family carries (level 2: on request, never in the brief).
_MISSION_CAP = 90

_FULL: dict[str, Callable[[], str]] = {}


def _family(name: str):
    """Register a family's full-set reader. Registration order IS the headlines' order — part of the cached prefix."""
    def reg(fn):
        _FULL[name] = fn
        return fn
    return reg


def _note(what: str, e: Exception) -> None:
    from loguru import logger
    logger.debug(f"catalog: {what} unread ({type(e).__name__}: {e})")


def words(path: str, default: str = "") -> str:
    try:
        from i18n import langs
        return str(langs.words(f"worker_brief.{path}", default=default) or default)
    except Exception as e:  # noqa: BLE001 — a missing pack never blocks a worker
        _note(path, e)
        return default


def content_review(actions):
    """One instruction, scoped to authored fields even when the tool is discovered mid-task."""
    fields = [f"{name}.{slot['key']}" for name, spec in actions.items() if isinstance(spec, dict)
              if isinstance(spec.get("slots"), dict) for slot in spec["slots"].values() if isinstance(slot, dict)
              and slot.get("from") == "composed" and isinstance(slot.get("key"), str) and slot["key"] in (spec.get("payload") or {})]
    return ", ".join(fields) + " → " + rule if fields and (rule := words("content_review")) else ""


def headlines(skip: tuple = ()) -> str:
    """One line per family, in a fixed order (part of the stable prefix)."""
    lines = [f"  · {name} — {line}" for name in FAMILIES if name not in skip and (line := words(f"families.{name}"))]
    return (words("catalog_intro") + "\n" + "\n".join(lines)) if lines else ""


def said_block() -> str:
    """His standing rules as DATA (`rules_bridge`), or ''."""
    try:
        from nucleo.workers import rules_bridge
        return rules_bridge.brief_block()
    except Exception as e:  # noqa: BLE001
        _note("his rules", e)
        return ""


def known_lines(goal: str) -> str:
    """What is already KNOWN about this errand (the playbook route table's route, the sources that walled or served before):
    facts about THIS task, so they stay in the brief while the network's how-to is a family. '' when nothing."""
    try:
        from nucleo.workers.prompts import context
        return (context._known_route_line(goal) + context._sources_line()).strip()
    except Exception as e:  # noqa: BLE001
        _note("what is known", e)
        return ""


@_family("search")
def _search() -> str:
    """FIRST family (V2-860 T3.1): our search service and the cards that PLAY — ours before the network or the browser."""
    return words("family_text.search")


@_family("browser")
def _browser() -> str:
    from nucleo.workers.prompts import web
    from nucleo.workers.prompts.drawer import _HUMAN_NAV_GUIDE
    from nucleo.workers.providers import claude as _c
    py = _c.bridge_python()
    try:
        from i18n import langs
        native = langs.current_language().native
    except Exception as e:  # noqa: BLE001
        _note("language", e)
        native = "English"
    return "\n\n".join([web.driving_block(py).rstrip(), _HUMAN_NAV_GUIDE.rstrip(), web.method_block(py).rstrip(),
                        web.close_block(native)])


@_family("mesh")
def _mesh() -> str:
    from nucleo.workers.prompts.context import _mesh_first_block
    return _mesh_first_block(browser=False)


@_family("sites")
def _sites() -> str:
    from i18n import langs
    from nucleo.routes import site_catalog
    return site_catalog.directive_block(site_catalog.resolve_locale(langs.current_code()))


@_family("widgets")
def _widgets() -> str:
    try:   # the ONE index the conversation reads too (`widgets.brief.index`): each card, its mission, every action
        from widgets import brief
        lines = [f"  · {line}" for line in brief.index(_MISSION_CAP, workers=True)]
    except Exception as e:  # noqa: BLE001
        _note("widgets", e)
        lines = []
    return words("family_text.widgets") + ("\n" + "\n".join(lines) if lines else "")


@_family("results")
def _results() -> str:
    from nucleo.workers.prompts.drawer import _with_presentation
    from nucleo.workers.prompts.research import sheet_contract
    return _with_presentation(sheet_contract())       # + the results surface's presentation budgets


@_family("library")
def _library() -> str:
    from nucleo.workers.prompts.surfaces import library_block
    return library_block()


@_family("third_party")
def _third_party() -> str:
    from nucleo.workers.prompts.surfaces import errand_block
    return errand_block()


@_family("decide")
def _decide() -> str:
    from nucleo.cli.bridge import _hint_decide
    return _hint_decide()


@_family("method")
def _method() -> str:
    from nucleo.workers.prompts.context import _METHOD_BLOCK
    return _METHOD_BLOCK


@_family("messaging")
def _messaging() -> str:
    return words("family_text.messaging")


@_family("schedule")
def _schedule() -> str:
    return words("family_text.schedule")


@_family("rules")
def _rules() -> str:
    return words("family_text.rules")


#: The families, in registration order (the order the headlines are listed in).
FAMILIES = tuple(_FULL)


@_family("widget")          # registered AFTER the headlines' list: only the `widget` playbook names it, no brief pays it
def _widget() -> str:
    """Stream just the data section on demand. Keep the path to the full contract in the guide."""
    from itertools import takewhile
    from pathlib import Path
    from widgets import install, paths
    from widgets.check import budgets as b
    contract = Path(paths.BUILTIN_ROOT) / "AGENTS.md"
    guide = words("family_text.widget").format(contract=contract, templates=", ".join(install.templates()), **budgets_named(b))
    with contract.open(encoding="utf-8") as lines:
        heading = next(line for line in lines if line.startswith("## Data contract "))
        return guide + "\n\n" + heading + "".join(takewhile(lambda line: not line.startswith("## "), lines))


def budgets_named(b) -> dict:
    """Every budget of `widgets/check/budgets.py` by its name in lower case, a size also in KB and MB: the text reads
    the figures from their one source, and a budget added there is there to name."""
    out = {k.lower(): v for k, v in vars(b).items() if k.isupper() and isinstance(v, int)}
    for k, v in list(out.items()):
        if k.endswith("_bytes"):
            out[k[:-6] + "_kb"], out[k[:-6] + "_mb"] = v // 1000, v // 1_000_000
    return out


def full(name: str) -> str:
    """A family's full set, with the real interpreter in every bridge line; an unknown name lists the families."""
    key = str(name or "").strip().lower()
    fn = _FULL.get(key)
    if fn is None:
        return words("catalog_unknown", "No family «{name}». Families: {names}.").format(
            name=name, names=", ".join(FAMILIES))
    text = fn() or ""
    py = ""
    try:
        from nucleo.workers.providers import claude as _c
        py = _c.bridge_python()
    except Exception as e:  # noqa: BLE001
        _note("interpreter", e)
    return with_py(text, py)


def with_py(text: str, py: str) -> str:
    """Every bare `python -m nucleo.` with the real interpreter; one already absolute (the browser's) stays."""
    return re.sub(r"(?<![/\w.])python -m nucleo\.", lambda _m: f"{py} -m nucleo.", text) if py else text
