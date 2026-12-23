#
# widgets/validator.py — static + runtime CONTRACT enforcement for a generated/modified widget (V2-098 split).
#
# A static analyzer with no state of its own ("does this widget's code obey the contract?"): the check of a draft
# (`widgets/check`) and the widget harness call it.
#
import json
import os
import re

from loguru import logger

from widgets import field_types, paths
from widgets import validator_js as _validator_js  # split out (refactor2710-99)
from widgets import validator_actions as _validator_actions  # split out (refactor2710-99)


def _keyword_collisions(wid: str, keywords: list) -> dict:
    """Map each of this widget's keywords to the OTHER catalog widgets already using it (case-insensitive).
    AGENTS.md asks for precise, non-overlapping keywords; this is the enforcement half."""
    from . import runtime
    mine = {str(k).strip().lower() for k in (keywords or []) if str(k).strip()}
    out: dict = {}
    for w in runtime.catalog():
        if w.get("id") == wid:
            continue
        theirs = {str(k).strip().lower() for k in (w.get("keywords") or [])}
        for k in sorted(mine & theirs):
            out.setdefault(k, []).append(w.get("id"))
    return out


# ── static house-rules scan (SEC-3) ──────────────────────────────────────────────────────────
# The runtime smoke-test proves view_data() RUNS; it does NOT prove the code obeys the isolation/no-network/no-XSS
# house rules (AGENTS.md). A headless agent can still emit innerHTML-with-interpolation (XSS), fetch/WebSocket
# (network from the client), dynamic import()/eval (dynamic code), or a non-stdlib import / hardcoded secret in
# data.py. These are STATIC red lines — enforce them, don't just ask for them in prose.


# stdlib-only is the contract for GENERATED widgets (an LLM-authored data.py must never reach into `connectors/`:
# that's the isolation invariant AGENTS.md/CLAUDE.md rely on). A SHIPPED widget whose job needs the engine (a
# connector, the language packs, the task progress, the log funnel) declares each package it imports in its own
# manifest (`engine:<module>` in `uses`), and that is read only for a folder under the built-in root
# (`paths.is_repo_source`): the folder is the trust anchor, so a generated widget that writes the same field grants
# itself nothing. Imports stay DEFERRED inside the functions that need them, so the catalog never pays for them.


def _imports_allowed(man: dict | None, folder: str) -> set[str]:
    """The non-stdlib packages this widget's data.py may import: `widgets`, plus what a shipped manifest declares."""
    from widgets import access
    return {"widgets"} | (access.engine_modules(man) if folder and paths.is_repo_source(folder) else set())


def _scan_data_py(src: str, allowed: set[str] | frozenset = frozenset({"widgets"})) -> str | None:
    import ast
    import sys
    try:
        tree = ast.parse(src)
    except Exception as e:
        return f"data.py does not parse: {e}"
    stdlib = getattr(sys, "stdlib_module_names", set())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            tops = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:     # a relative import (from .. import store) is allowed
            tops = [(node.module or "").split(".")[0]]
        else:
            continue
        for top in tops:
            if top and top not in stdlib and top not in allowed:
                return f"data.py imports non-stdlib '{top}' (data.py must be stdlib-only)"
    for rx in _validator_actions._SECRET_RX:
        if rx.search(src):
            return "data.py contains a hardcoded secret/credential"
    return None


def _manifest(d: str, wid: str) -> tuple[dict, str | None]:
    """The folder's manifest and what is wrong with its identity (title, keywords nobody else owns), or None."""
    man_p = os.path.join(d, "manifest.json")
    if not os.path.isfile(man_p):
        return {}, "no manifest.json produced"
    try:
        man = json.load(open(man_p, encoding="utf-8"))
    except Exception as e:
        return {}, f"manifest.json invalid: {e}"
    if not man.get("title") or not isinstance(man.get("keywords"), list) or not man.get("keywords"):
        return man, "manifest missing title/keywords"
    # Keyword anti-collision: if EVERY keyword is already owned by other widgets, this one is unidentifiable by
    # voice (or hijacks an existing identity) -> reject. Partial overlaps are allowed but logged; identify()
    # handles them with disambiguation candidates, and stripping them here would regress older widgets' recall.
    kws = [str(k).strip() for k in man["keywords"] if str(k).strip()]
    coll = _keyword_collisions(wid, kws)
    if kws and len(coll) >= len({k.lower() for k in kws}):
        owners = sorted({o for v in coll.values() for o in v})
        return man, (f"all keywords already belong to other widgets ({', '.join(owners)}) — "
                     f"the widget would be unidentifiable; use distinctive keywords")
    if coll:
        logger.warning(f"widget-agent: '{wid}' keyword collisions (identify() will disambiguate): {coll}")
    return man, field_types.problem(man.get("actions", {}))


def _stamp(man: dict, d: str, wid: str, stamp_origin: bool) -> None:
    """Write what the generator owes a manifest it just produced: its id, `origin:"user"`, its `screens`.

    Folder name is authoritative. `origin:"user"` is stamped ONLY when the caller is the generator, i.e. when
    this widget was JUST created by the operator (V2-083) — that is what the Config Widgets tab reads for its
    "built-in"/"yours" badge, and built-ins are read off their folder (`paths.shipped`) instead.

    ⚠️ `stamp_origin` exists because this same validator is ALSO the contract check `make test-widgets` runs over
    the WHOLE catalog, and there the stamp is plain wrong: measured 2026-08-28, one harness run relabelled 15
    SHIPPED widgets — `musica`, `youtube`, `navegador`, `results` among them — as user-created, `results` losing
    an explicit `origin:"builtin"` it already had. Nothing failed; the manifests were simply rewritten on disk,
    waiting for someone to commit them. A check that MUTATES what it is checking has to be told when it may."""
    _dirty = False
    if man.get("id") != wid:
        man["id"] = wid
        _dirty = True
    if stamp_origin and man.get("origin") != "user" and not paths.is_repo_source(d):
        man["origin"] = "user"
        _dirty = True
    # V2-792 — every widget the generator writes carries how it lives on several screens. The agent is asked to
    # decide it; if it did not, the resolved default is written (an output channel ⇒ single), so no widget it
    # touches — new, or an older one being modified — is left without the declaration.
    from . import screen_policy
    if stamp_origin and "screens" not in man:
        man["screens"] = screen_policy.of(man)
        _dirty = True
    if _dirty:
        json.dump(man, open(os.path.join(d, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def _static_rest(man: dict, d: str, wid: str) -> str | None:
    """Everything the contract says that can be READ off the folder: nothing here runs or writes the widget."""
    js_p = os.path.join(d, "widget.js")
    js_src = open(js_p, encoding="utf-8").read() if os.path.isfile(js_p) else ""
    if not js_src or "export function render" not in js_src:
        return "widget.js missing or has no `export function render`"
    js_bad = _validator_js._scan_widget_js(paths.client_source(d))                        # static house-rules gate (SEC-3): no XSS/network/dynamic code
    if js_bad:
        return js_bad
    dp = os.path.join(d, "data.py")
    data_src = ""
    if os.path.isfile(dp):
        data_src = open(dp, encoding="utf-8").read()
        data_bad = _scan_data_py(data_src, _imports_allowed(man, d))   # stdlib-only + no hardcoded secrets
        if data_bad:
            return data_bad
        sync_bad = _validator_actions._validate_actions_sync(man, data_src, d)  # declared actions <-> apply_action must match (V2-025)
        if sync_bad:
            return sync_bad
    elif (man.get("kind") or "passive") != "backed" and (man.get("actions") or {}):
        return "manifest declares actions but the widget has no data.py to handle them"
    bg_bad = _validator_actions._validate_background(man, data_src)         # background cycle valid + passive needs tick() (V2-034)
    if bg_bad:
        return bg_bad
    from . import screen_policy
    scr_bad = screen_policy.problem(man)                 # V2-792: a value, and never shared with an output channel
    if scr_bad:
        return scr_bad
    from . import access                                 # what it reaches is declared: well-formed, its hosts named
    if (use_bad := access.problem(man, d)):
        return use_bad
    from . import state_decl                             # V2-884: a declared state is well-formed, or none
    if (st_bad := state_decl.problem(man)):
        return st_bad
    from . import validator_protocol                     # the protocol: targets, collections, acts — or none yet
    if (pr_bad := validator_protocol.problem(man)):
        return pr_bad
    return _validator_actions._validate_end_states(man) or _validator_actions._validate_controls(man)   # D3; a control's screens


def static_problem(folder: str, wid: str = "") -> str | None:
    """What is wrong with the widget in `folder`, READ and never run — any folder, a draft included."""
    wid = wid or os.path.basename(os.path.normpath(folder))
    man, bad = _manifest(folder, wid)
    return bad or _static_rest(man, folder, wid)


def _runs(d: str, wid: str) -> str | None:
    """data.py compiles and `view_data(q="")` RUNS and RETURNS a dict — never raises. This is the isolation gate:
    a widget that blows up at runtime never reaches the catalog (a friendly {"error": ...} state is fine)."""
    dp = os.path.join(d, "data.py")
    if not os.path.isfile(dp):
        return None
    import py_compile
    try:
        py_compile.compile(dp, doraise=True)
    except Exception as e:
        return f"data.py does not compile: {e}"
    try:
        from widgets import hooks
        hooks.fresh(wid)                            # the just-written code, not a cached import (fork, modify)
        why = hooks.loads(wid)                      # here a python that does not load is said, not NONE
        if why:
            return f"view_data() raised at runtime: {why}"
        out = hooks.call(wid, "view_data", q="", wait=hooks.READ_S, strict=True)
        if out is not hooks.NONE and not isinstance(out, dict):
            return "view_data() must return a dict"
    except Exception as e:
        return f"view_data() raised at runtime: {type(e).__name__}: {e}"
    return None


def _validate(wid: str, *, stamp_origin: bool = False) -> tuple[bool, str]:
    """The widget must meet the contract before we trust it in the catalog: read first, run only what reads clean."""
    d = paths.dir_for(wid) or paths.new_dir(wid)
    man, bad = _manifest(d, wid)
    if bad:
        return False, bad
    _stamp(man, d, wid, stamp_origin)
    bad = _static_rest(man, d, wid) or _runs(d, wid)
    if bad:
        return False, bad
    init_p = os.path.join(d, "__init__.py")
    if not os.path.isfile(init_p):
        open(init_p, "w").close()
    return True, ""
