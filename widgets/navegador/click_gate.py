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
     `allow` runs it. When the rule asks, for a type at or above the level that asks even with a clear order
     (`consent.ask_at`: money) his yes is the GRANT of the question that asked for THIS act — its type and the site the
     task's tab is on, fixed here when it was asked and computed again here from the page now
     (`circuit/ask_trace.grant`): a plain yes, never his go-ahead to start the task, read by identity and spent by the
     act it allows (one yes, one act; a second payment on the same site is another question). The amount is not bound
     to the grant: the question says it, and the act that spends it is the next one of that type on that site. For
     any other type a sentence of his on the task's row that the call cites (`confirmed_by`, read by
     `exit_risk.his_own_words`) is his yes — an open class: it still compares words.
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
       "adding `--commits {cls} --confirmed-by \"<his words>\"`. If he ALREADY said so on this task, do not ask: "
       "repeat the act now citing those words.")
#: For money: the question declares the act it asks for, and his yes to it allows that act once — nothing is cited.
ASK_FOR = ("NOT DONE — this act is «{cls}»{seen} and needs his yes to THIS act. Ask him ONE yes/no question that says "
           "what you are about to do, on which site, for how much and why, declaring the act: `python -m "
           "nucleo.cli.bridge ask \"<question>\" --for {cls}`, and END YOUR TURN. When he says yes, repeat this same act "
           "with `--commits {cls}`: his yes allows it once.")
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
      out.method = (form.getAttribute("method") || "").toLowerCase();       // "" = the page declares none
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
    return bool(f) and f.get("tag") == "a" and f.get("role") == "a" and _an_address(f.get("target")) \
        and not f.get("form") and not f.get("submit")


#: The `<input>` types that ACTIVATE something when acted on (HTML's own names); every other input HOLDS a value.
_ACTS = ("submit", "button", "image", "reset")


def _an_address(to) -> bool:
    """Does it lead somewhere — an address, never none (`#`, a script)?"""
    to = str(to or "").strip().lower()
    return bool(to) and not to.startswith(("#", "javascript:"))


def _inert(f: dict | None, enter: bool) -> bool:
    """Acting on it activates nothing, by the page's structure: a plain link opens an address; with nothing focused
    a key goes to the page itself; a form the page declares sent by GET opens an address too; and a control that HOLDS a value — a place to write in, a choice in a list, a box
    to tick — only takes the value, unless the act presses Enter on it, which sends its form. What is read is the act
    that activates (a button), never a control of the page that only holds what will be sent."""
    if not f:
        return False
    if _a_link(f) or f.get("tag") in ("body", "html"):
        return True
    if f.get("form") and (f.get("method") == "get" or (not f.get("method") and _an_address(f.get("target")))):
        return True      # a form the page DECLARES sent by GET (its method, or with none its address) opens an address
        # like a link; one with neither is sent by the page's script — a payment sheet, a sign-up — and is read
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
    how = f"sent by {str(f['method']).upper()}" if f.get("method") else "that declares no method (the page's script sends it)"
    sends = (f"inside a form {how} to {f.get('target') or 'this page'}"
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
    return _decided(task_id, cls, args, _seen(f), f)


def _strictest(prefer: str) -> str:
    """Which of the two commit types an act of unknown type is taken as: the one his rules treat MORE strictly
    (`never` over `ask` over `allow`), `prefer` when they treat both alike — so «allow payments, never hand my details»
    is never opened by an act nobody could read."""
    from nucleo import consent
    rank = {"never": 2, "ask": 1}
    by = {c: rank.get(consent.class_policy(c), 0) for c in COMMITS}
    other = next(c for c in COMMITS if c != prefer)
    return other if by[other] > by[prefer] else prefer


def _decided(task_id: str, cls: str, args: dict | None, seen: str, f: dict | None = None) -> tuple[bool, str]:
    """The one consent rule over a commit of type `cls`, then his yes to it, else back to its driver."""
    from nucleo import consent
    from nucleo.workers import exit_risk
    v = consent.decide_act(cls)                       # the ONE rule, with his rules; its own `consent` event
    if v.get("verdict") == consent.REFUSE:
        return _said(task_id, cls, "refused", False, f"NOT DONE — his rule forbids it ({cls}). Tell him so and end.")
    if not consent.asks(v):
        return _said(task_id, cls, str(v.get("why") or "his rule allows it"), True, "")
    uid = _row_of(task_id)
    if not uid:
        return _said(task_id, cls, "no task to ask through", False,
                     f"NOT DONE — this act is «{cls}»{seen}, it needs his yes and this tab belongs to no task of "
                     "his. End and say so.")
    if consent.always_asks(cls):                                  # money: his yes to the question that asked for THIS act
        from nucleo.circuit import ask_trace
        ref = _host((f or {}).get("page")) or tab_host(task_id)
        got = ask_trace.grant(uid, cls, ref)
        if got == ask_trace.GRANTED and ask_trace.spend(uid, cls, ref):
            return _said(task_id, cls, "his yes to this act", True, "")
        if got == ask_trace.REFUSED:
            return _said(task_id, cls, "he said no", False,
                         f"NOT DONE — he said no to this act ({cls}{seen}). Tell him it was not done and end.")
        return _said(task_id, cls, "handed back: ask him", False, ASK_FOR.format(cls=cls, seen=seen))
    cited = " ".join(str((args or {}).get(CONFIRMED_BY) or "").split())
    cited = "" if _a_no(cited) else cited             # a «no» of his is his too, and it confirms nothing
    if cited and exit_risk.his_own_words(uid, cited):
        return _said(task_id, cls, "his own words on this task", True, "")
    return _said(task_id, cls, "handed back: ask him", False, ASK.format(cls=cls, seen=seen))


def _host(page) -> str:
    """The site of a page as the facts name it (`host/path`) or as an address (`https://host/path`): its host."""
    p = str(page or "").strip().lower()
    return (p.split("://", 1)[1] if "://" in p else p).split("/", 1)[0]


def tab_host(nav_task: str) -> str:
    """The site the tab `nav_task` is on now, or ""."""
    try:
        from widgets.navegador.tasks import store
        return _host((store.get(str(nav_task)) or {}).get("url"))
    except Exception as e:  # noqa: BLE001 — unread: no site, and a question for money cannot name its act
        from loguru import logger
        logger.debug(f"click_gate: the tab's site unread ({e!r})")
        return ""


def asked_for(rec, kind: str) -> tuple[dict | None, str]:
    """The act a worker's question asks him for (`bridge ask --for <type>`), fixed HERE, by the door that owns the
    browser's types: `{type, ref}` with the site the task's tab is on — the worker names the type, never the act's
    identity. `(None, why)` when the type is no declared one, or no act of the browser this question can name."""
    from nucleo.events import vocabulary
    k = vocabulary.bare(kind)
    if not vocabulary.declared(k):
        return None, f"«{kind}» is no declared act type: `--for` takes {' or '.join(COMMITS)}"
    if k not in COMMITS:
        return None, f"a question for «{k}» is asked by its act's own door: do the act, and its door asks him"
    host = tab_host(str(getattr(rec, "nav_task", "") or ""))
    if not host:
        return None, "the question for this act names its site: open the page you will act on first, then ask"
    return {"type": k, "ref": host}, ""


def _a_no(cited: str) -> bool:
    """Do the cited words say NO — the declared no of his language, alone or opening the sentence?"""
    from nucleo.request import consent_ask
    words = lambda t: "".join(ch if ch.isalnum() else " " for ch in str(t or "").casefold()).split()   # noqa: E731
    no = words(consent_ask.yes_no()[1])
    return bool(no) and words(cited)[:len(no)] == no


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
