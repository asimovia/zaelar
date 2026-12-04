"""widgets/navegador/click_gate.py — a browser act that COMMITS him crosses the worker's one consent rule.

The browser is a hand: it never decides, waits for him or speaks to him. Before an act that can SEND something (a
click, an Enter, a `--submit`) it returns the FACTS of what is about to be acted on, and this door reads them:

  1. WHAT THE ACT IS. Its driver may declare it (`commits`: one of `COMMITS`, types of `nucleo/events/vocabulary`).
     Declared or not, an act that is not a plain link is read by the decision model (`nucleo/jev.decide`, a bounded
     choice among the vocabulary's own types and «a step of the browsing») over the page's facts — the element, its
     form and where it sends, the page. No table of words of ours: the candidates are declared types. Only a PROVEN
     step runs as a step; anything else is a commit — when the reading is not sure which, the one his rules treat
     more strictly. So a worker
     that presses «pay» without declaring it is stopped by the facts, not by its own word.
  2. WHO DECIDES. The ONE consent rule for that type, with his rules (`consent.decide_act`): `never` refuses it,
     `allow` runs it. When the rule asks, a sentence of his on the task's row that the call cites (`confirmed_by`,
     read by `exit_risk.his_own_words`: no model, only provenance) is his yes — and for a type at or above the level
     that asks even with a clear order (`consent.ask_at`: money), only what he said AFTER he was asked about this act.
     What each type IS, the policy of each and that level are the ADN's (`nucleo/genesis.json`), never this file's.
  3. ELSE THE ACT GOES BACK to its driver at once, with the fact and what to do: ask him one question through its own
     bridge and end its turn. He answers the task, the worker is resumed with his words and repeats the act citing
     them. A tab no task owns has no one to ask through: its commit is refused.

When the decision model cannot be asked (off, no key, slow) or the page cannot be read, nobody read the act and the
door fails CLOSED: every act that is not a step by the page's structure is a commit and waits for his yes, whatever its
driver calls it.
"""
from __future__ import annotations

import asyncio

#: The event types a browser act may be — the vocabulary's own web types, never a list of words of a page.
COMMITS = ("web.commit", "payment.authorize")
#: What its driver calls an act that commits nothing; and a reading that looked and was not sure which commit it is.
STEP, UNSURE = "step", "?"
#: The fields of a browser call that carry the declaration and the sentence of his it cites.
DECLARED, CONFIRMED_BY = "commits", "confirmed_by"
#: How long the reading of one act may take before the act goes back to be declared.
READ_S = 3.0

ASK = ("NOT DONE — this act is «{cls}»{seen} and needs his yes; nothing on this task's row says it. Ask him ONE "
       "question that says what you are about to do, on which site, for how much and why (`python -m nucleo.cli.bridge ask "
       "\"<question>\"`), and END YOUR TURN: you are resumed with his answer. If it is a yes, repeat this same act "
       "adding `--commits {cls} --confirmed-by \"<his words>\"`. {how}")
#: …and which words of his count: for most acts any sentence of his on this task; for money, his yes to THIS act.
ASK_SAID = "If he ALREADY said so on this task, do not ask: repeat the act now citing those words."
ASK_STRICT = ("Only his answer to THIS question counts — ask it so that he answers yes or no, and cite his answer "
              "whole; a yes from before it, or one already used for another payment, does not.")
#: Read by the page: the FACTS of the element an act is about. Never throws; an unreadable branch stays empty.
JS_FACTS = r"""
(el) => {
  const out = {tag: "", role: "", type: "", edits: false, label: "", submit: false, form: false, method: "",
               target: "", fields: "", title: "", page: ""};
  try { out.page = location.host + location.pathname; out.title = (document.title || "").slice(0, 120); } catch (e) {}
  if (!el || !el.tagName) return out;
  try {
    const attr = (n) => (el.getAttribute && el.getAttribute(n)) || "";
    out.tag = el.tagName.toLowerCase();
    out.role = attr("role") || out.tag;
    out.label = (attr("aria-label") || attr("title") || el.value || el.innerText || el.textContent || "")
      .trim().replace(/\s+/g, " ").slice(0, 120);
    const type = attr("type").toLowerCase();
    out.type = type;
    out.edits = out.tag === "textarea" || !!el.isContentEditable;
    out.submit = (out.tag === "button" && (type === "submit" || type === "")) ||
                 (out.tag === "input" && (type === "submit" || type === "image"));
    const form = el.closest ? el.closest("form") : null;
    out.form = !!form;
    if (form) {
      out.method = (form.getAttribute("method") || "get").toLowerCase();
      out.target = form.getAttribute("action") || "";
      out.fields = Array.from(form.querySelectorAll("input, select, textarea"))
        .map((f) => f.getAttribute("autocomplete") || f.getAttribute("name") || f.getAttribute("id") || "")
        .filter(Boolean).join(", ").slice(0, 400);
    }
    if (!out.target) out.target = attr("href");
  } catch (e) {}
  return out;
}
"""


async def facts(page, handle=None, at=None) -> dict | None:
    """The facts of what this act is about: the element (`handle`), the one under a pixel (`at`), else the focused
    one (what an Enter acts on). None when the page could not be read."""
    try:
        if handle is not None:
            return await handle.evaluate(JS_FACTS)
        if at is not None:
            return await page.evaluate("([x, y]) => (" + JS_FACTS + ")(document.elementFromPoint(x, y))",
                                       [at[0], at[1]])
        return await page.evaluate("() => (" + JS_FACTS + ")(document.activeElement)")
    except Exception as e:  # noqa: BLE001 — unread: nobody saw the act, and it goes back to be declared
        from loguru import logger
        logger.debug(f"click_gate: the act's facts unread ({e!r})")
        return None


def _a_link(f: dict | None) -> bool:
    """A plain link sends nothing: it opens an address. A structural fact of the page, no word of it — an anchor that
    is dressed as a button, or whose address is none (`#`, a script), is not one and is read like any button."""
    to = str((f or {}).get("target") or "").strip().lower()
    return bool(f) and f.get("tag") == "a" and f.get("role") == "a" and bool(to) and not to.startswith(("#", "javascript:")) \
        and not f.get("form") and not f.get("submit")


#: The `<input>` types that ACTIVATE something when acted on (HTML's own names); every other input HOLDS a value.
_ACTS = ("submit", "button", "image", "reset")


def _inert(f: dict | None, enter: bool) -> bool:
    """Acting on it activates nothing, by the page's structure: a plain link opens an address; with nothing focused
    a key goes to the page itself; and a control that HOLDS a value — a place to write in, a choice in a list, a box
    to tick — only takes the value, unless the act presses Enter on it, which sends its form. What is read is the act
    that activates (a button), never a control of the page that only holds what will be sent."""
    if not f:
        return False
    if _a_link(f) or f.get("tag") in ("body", "html"):
        return True
    holds = bool(f.get("edits")) or f.get("tag") == "select" \
        or (f.get("tag") == "input" and str(f.get("type") or "text") not in _ACTS)
    return holds and not enter


def _seen(f: dict | None) -> str:
    """The fact as its driver is told it: what the act is on."""
    if not f or not (f.get("label") or f.get("role")):
        return ""
    return f" ({f.get('role') or 'element'} «{f.get('label') or '?'}» on {f.get('page') or 'this page'})"


def read(f: dict | None, task_id: str = "") -> str:
    """What this act IS, read by the decision model over the page's facts: `step` · one of `COMMITS` · "" when nobody
    could read it. Blocking (one round trip): call it off the loop. Only a proven step is a step; a reading that is
    not sure between the two commits takes the stricter one."""
    if not f:
        return ""
    from nucleo import jev
    sends = (f"inside a form sent by {str(f.get('method') or 'get').upper()} to {f.get('target') or 'this page'}"
             if f.get("form") else f"not inside a form{'; it leads to ' + f['target'] if f.get('target') else ''}")
    evidence = (f"the element acted on: {f.get('role') or f.get('tag') or 'element'} «{f.get('label') or ''}»\n{sends}\n"
                f"the form's fields: {f.get('fields') or '(none)'}\nthe page: {f.get('title') or ''} — {f.get('page') or ''}")
    cands = _web_acts()                               # the ADN's own words for each type: declared data
    if not cands:
        return ""
    d = jev.decide("What does this act on a web page do, for the person in whose name it is done?", evidence, cands,
                   abstain=False, source="browser", task_id=str(task_id), deadline_s=READ_S, effect_class="external",
                   background=False)
    if d.get("status") not in ("selected", "no_match", "abstained"):
        return ""                                     # nobody chose: off, no key, slow
    chosen = (d.get("chosen") or [""])[0] if d.get("status") == "selected" else ""
    return chosen if chosen in (STEP, *COMMITS) else UNSURE


async def may_act(task_id: str, args: dict | None, page=None, handle=None, at=None, *,
                  enter: bool = False) -> tuple[bool, str]:
    """(may this act run?, what its driver is told when not). `enter`: the act presses Enter on the element."""
    cls = str((args or {}).get(DECLARED) or "").strip()
    if cls and cls != STEP and cls not in COMMITS:
        return False, f"NOT DONE — unknown act type «{cls}»: `--commits` takes {STEP} or one of {', '.join(COMMITS)}."
    f = None
    if cls not in COMMITS:                            # a declared commit is already the stricter reading
        f = await facts(page, handle, at) if page is not None or handle is not None else None
        if _inert(f, enter):
            return True, ""
        was = await asyncio.to_thread(read, f, task_id)
        if was == STEP:
            return True, ""
        if was not in COMMITS:                        # nobody read it, or not surely: it fails CLOSED — a commit,
            cls = _strictest(prefer=COMMITS[1] if was == UNSURE else COMMITS[0])   # by his strictest rule of the two
            _said(task_id, cls, f"{'unsure' if was == UNSURE else 'unread'}: taken as a commit", False, "")
        else:
            cls = was
    return _decided(task_id, cls, args, _seen(f))


def _strictest(prefer: str) -> str:
    """Which of the two commit types an act of unknown type is taken as: the one his rules treat MORE strictly
    (`never` over `ask` over `allow`), `prefer` when they treat both alike — so «allow payments, never hand my details»
    is never opened by an act nobody could read."""
    from nucleo import consent
    rank = {"never": 2, "ask": 1}
    by = {c: rank.get(consent.class_policy(c), 0) for c in COMMITS}
    other = next(c for c in COMMITS if c != prefer)
    return other if by[other] > by[prefer] else prefer


def _decided(task_id: str, cls: str, args: dict | None, seen: str) -> tuple[bool, str]:
    """The one consent rule over a commit of type `cls`, then his own words on the task, else back to its driver."""
    from nucleo import consent
    from nucleo.workers import exit_risk
    v = consent.decide_act(cls)                       # the ONE rule, with his rules; its own `consent` event
    if v.get("verdict") == consent.REFUSE:
        return _said(task_id, cls, "refused", False, f"NOT DONE — his rule forbids it ({cls}). Tell him so and end.")
    if not consent.asks(v):
        return _said(task_id, cls, str(v.get("why") or "his rule allows it"), True, "")
    uid = _row_of(task_id)
    cited = " ".join(str((args or {}).get(CONFIRMED_BY) or "").split())
    cited = "" if _a_no(cited) else cited             # a «no» of his is his too, and it confirms nothing
    since = _asked_since(uid, cls)                    # 0.0: any sentence of his · None: not asked yet · else: asked then
    strict = since != 0.0
    if cited and uid and since is not None and (not strict or _a_yes(cited)) \
            and exit_risk.his_own_words(uid, cited, since, whole=strict):
        if strict:
            _spent(uid, cls)                          # his yes was to THAT act: the next one is asked again
        return _said(task_id, cls, "his own words on this task", True, "")
    if not uid:
        return _said(task_id, cls, "no task to ask through", False,
                     f"NOT DONE — this act is «{cls}»{seen}, it needs his yes and this tab belongs to no task of "
                     "his. End and say so.")
    _handed_back(uid, cls)
    return _said(task_id, cls, "handed back: ask him", False,
                 ASK.format(cls=cls, seen=seen, how=ASK_STRICT if strict else ASK_SAID))


def _a_yes(cited: str) -> bool:
    """Do the cited words say YES — the declared yes of his language, alone or opening the sentence
    (`consent_ask.declared_answer`)? A «no» he answered is his too, and it is never a yes."""
    from nucleo.request import consent_ask
    return "yes" in (consent_ask.declared_answer(cited), consent_ask.declared_answer(cited, lead=True))


def _a_no(cited: str) -> bool:
    """Do the cited words say NO — the declared no of his language, alone or opening the sentence?"""
    from nucleo.request import consent_ask
    words = lambda t: "".join(ch if ch.isalnum() else " " for ch in str(t or "").casefold()).split()   # noqa: E731
    no = words(consent_ask.yes_no()[1])
    return bool(no) and words(cited)[:len(no)] == no


def _spent(uid: str, cls: str) -> None:
    """The mark of a strict commit is used once: the act his yes allowed is the only one it allows."""
    try:
        from nucleo.circuit import ledger
        st = ledger.store()
        st.artifact_put(uid, SLOT, {k: v for k, v in dict(st.artifact_get(uid, SLOT) or {}).items() if k != cls})
    except Exception as e:  # noqa: BLE001 — unspent: his yes still names a moment before the next hand-back
        from loguru import logger
        logger.debug(f"click_gate: the handed-back mark not spent ({e!r})")


#: The row slot of a commit the door handed back: `{type: when}` — when he was about to be asked about it.
SLOT = "browser_commit"


def _web_acts() -> dict:
    """`{type: what it is}` for the reading — the ADN's (`genesis.consent.web_acts`): `step` and every type of `COMMITS`."""
    try:
        import genome
        acts = dict((genome.genesis().get("consent") or {}).get("web_acts") or {})
        return {k: str(acts[k]) for k in (STEP, *COMMITS)} if all(acts.get(k) for k in (STEP, *COMMITS)) else {}
    except Exception as e:  # noqa: BLE001 — unread: nobody reads the act, and it goes back to be declared
        from loguru import logger
        logger.debug(f"click_gate: the web acts of the genesis unread ({e!r})")
        return {}


def _asked_since(uid: str, cls: str) -> float | None:
    """From when his words count as his yes to a commit of type `cls`. A type below the level that asks even with a
    clear order (`consent.ask_at`) takes any sentence of his on the task (0.0). A type at or above it — money —
    takes only what he said AFTER this door handed that act back to be asked about: None until it has."""
    from nucleo import consent
    from nucleo.events import vocabulary
    if consent.LEVELS.index(vocabulary.level_of(cls)) < consent.LEVELS.index(consent.ask_at(cls)):
        return 0.0
    try:
        from nucleo.circuit import ledger
        at = float((ledger.store().artifact_get(uid, SLOT) or {}).get(cls) or 0) if uid else 0.0
        return at or None
    except Exception as e:  # noqa: BLE001 — unread: he is asked
        from loguru import logger
        logger.debug(f"click_gate: the handed-back mark unread ({e!r})")
        return None


def _handed_back(uid: str, cls: str) -> None:
    """Note on the row WHEN this commit was first handed back: his answer after it is his yes to it."""
    try:
        import time

        from nucleo.circuit import ledger
        st = ledger.store()
        was = dict(st.artifact_get(uid, SLOT) or {})
        if not was.get(cls):
            st.artifact_put(uid, SLOT, {**was, cls: time.time()})
    except Exception as e:  # noqa: BLE001 — unmarked: his yes to a strict type is asked again
        from loguru import logger
        logger.debug(f"click_gate: the handed-back mark not written ({e!r})")


def _row_of(task_id: str) -> str:
    """The task row whose worker drives this tab, or "" (his own browsing, a pilot with no task)."""
    try:
        from nucleo import dispatch
        rec = dispatch.record_by_nav_task(str(task_id))
        return str(getattr(rec, "uid", "") or "") if rec is not None else ""
    except Exception as e:  # noqa: BLE001 — unread: no row, and a commit with no row is refused
        from loguru import logger
        logger.debug(f"click_gate: the tab's task unread ({e!r})")
        return ""


def _said(task_id: str, cls: str, why: str, ok: bool, told: str) -> tuple[bool, str]:
    """The door's one record of an act it read or decided: its type, the verdict and why."""
    try:
        from voice.observer import emit
        emit("widget", "browser_commit", text=f"{cls or 'unread'} → {'run' if ok else 'not done'} ({why})",
             extra={"id": "navegador", "task": str(task_id), "class": cls, "verdict": "run" if ok else "refused",
                    "why": why})
    except Exception as e:  # noqa: BLE001 — the record never decides the act
        from loguru import logger
        logger.debug(f"click_gate: event not emitted ({e!r})")
    return ok, told
