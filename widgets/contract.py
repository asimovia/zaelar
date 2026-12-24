"""widgets/contract.py — a DESTRUCTIVE action with no selector is REFUSED, never widened (V2-705, Nivel 0).

## The measured incident

2026-09-15 18:03:25, session 878b0122. The operator said «remove the appointment tomorrow at seven — it was
just a test». The fast brain called `agenda.cancel_meeting` with `payload: {}`. The handler read «no title
and no date» as «every meeting», and for each row it called Google: **147 DELETE requests against his real
calendar in sixty seconds, 100 of them accepted**. Locally, every appointment was gone; what came back later
were the 46 rows another calendar re-synced.

It was not the first time. Every `cancel_meeting` the model has ever issued arrived with an empty payload —
3 of 3 in fourteen days (09-12 20:04 «Can you remove the appointment», 09-12 20:07, 09-15 18:03) — and the
manifest declares `title: string` for it. Nothing between the model and the handler read that declaration.

## The rule, and why it lives HERE

`server_api._dispatch` is the SINGLE funnel for every widget mutation — the UI button, the brain's
`widget_data`, the worker's `hbwidget`, cron. So this is the one place a contract can be enforced for all
of them at once, which is what «piensa en global» asks for. The rule is deliberately NARROW:

  · only an action that is DESTRUCTIVE — explicitly `confirm:true`, or NAMED as removing, cancelling,
    deleting, dropping, discarding, disconnecting (a closed verb set in both languages; the name, never the
    description's prose);
  · only when the manifest declares a SELECTOR for it — the key that names WHICH item it acts on
    (`refs.id_field_for_action`, else the first declared payload key, the convention every manifest
    already follows) — and that key is not marked optional;
  · and that selector arrives EMPTY.

Then the action is refused with the same shape every `apply_action` already answers (`ok: False`, a
speakable `message`, a diagnostic `error`), plus the `options` the widget's own `ref_index` lists for that
field, so the next turn can name one. An empty selector on a destructive action means «I did not understand
which one» — it can never mean «all of them». «All of them» has its own actions (`clear_all`, `clear_range`),
each behind a confirm gate.

What this does NOT touch: creations (`add_meeting` with a missing hour is the handler's business), view
actions, whole-wipe actions that declare no selector at all (their friction is the confirm gate), and any
selector the manifest itself calls optional. Measured against fourteen days of events before shipping: the
only data-ops this refuses are the three that emptied the calendar.
"""
from __future__ import annotations

import re

# A closed set: the verbs whose action REMOVES something. Same doctrine as `actions._IRREVERSIBLE_RE` (local
# to the widget layer, never a verb table about intent): it reads the action's NAME, never the operator's
# sentence and — see `is_destructive` — never the description either.
_DESTRUCTIVE_RE = re.compile(
    r"\b(cancel|cancels|remove|removes|delete|deletes|drop|drops|trash|wipe|wipes|forget|forgets|discard|"
    r"discards|unfollow|unsubscribe|disconnect|disconnects|"
    r"cancela|cancelar|elimina|eliminar|borra|borrar|quita|quitar|descarta|descartar|vac[ií]a|vaciar|"
    r"congela|congelar|desconecta|desconectar|olvida|olvidar|papelera)\b",
    re.I,
)

#: Only to LIST the slots a call left unmet (`unfilled`): whether a SELECTOR is optional is declared on the action's
#: `ref` (`refs.selector_is_optional`), never read off prose. Open rest of that class (INI-083 H5): this list too.
_OPTIONAL_RE = re.compile(r"opcional|optional", re.I)

#: The refusal's machine-readable reason. Stable: tests and the observability line read it.
SELECTOR_MISSING = "selector_missing"
#: a refusal that is a QUESTION to him — what he named is not there, or is several, or he named none: no act of
#: this answer runs after it, only reads, until his next words (`conversation.gateway.outbox.ASKS`)
ASKS_WHICH = {"asks": "which"}
#: The field a backed widget's owner receives when its read-only answer NAMED the order it accepted (`result.ref`,
#: `server_api._route_backed`): the reference its ack gave the caller. The route's own field — never the payload's
#: `ref`, which a card may read as something of its own (the messaging composer's Send).
ORDER_REF = "order_ref"
#: The guard could not judge the call (V2-710 T0.3). Distinct from `selector_missing` on purpose: that one
#: says «name which one», this one says «I could not check, so I did not do it» — a different thing for the
#: caller to act on, and a different thing for the operator to hear.
GUARD_ERROR = "guard_error"
#: An act the widget's manifest does not declare (V2-980-T11): refused at the door, for every widget and every caller.
ACT_UNKNOWN = "act_unknown"

_MAX_OPTIONS = 8
#: An act whose call fills NONE of the slots it declares (V2-879): the call speaks its own vocabulary. Measured: «pon un
#: temporizador de 10 minutos» sent `timer.set {"minutes": 10}` (and `{"duration": 600}`) to a card that reads
#: `seconds`; the card set 0, answered `ok`, and the turn said «Listo» over a timer that never ran — 4 of 4, es and en.
SLOTS_UNFILLED = "slots_unfilled"
#: The call names something its act does not declare (`undeclared`): a VALUE outside a field's declared set (`types`,
#: `field_types.value_of`), or a FIELD it neither declares nor folds (V2-950 S0) — refused, named, never read as the
#: default in silence. Which acts each rule reads is data:
VALUE_UNKNOWN, FIELD_UNKNOWN, DAY_MISMATCH = "value_unknown", "field_unknown", "day_mismatch"
#: a MODEL wrote a day field in another form than `<code> YYYY-MM-DD` (INI-083 H7b): refused at the doors a model writes
#: through (`model_form`), never at the funnel every caller shares — a picker's bare date asserts no weekday
DAY_FORM = "day_form"
#: an OWNER's refusal (its `would_refuse`, read at every door a model writes through): a new instant that has already
#: passed, refused with the instant it resolved and the same weekday one week on as data (`resolved`, `next`); nothing
#: is said for it
IN_THE_PAST = "in_the_past"
#: `irreversible or no ref`: an act that removes, leaves the machine or fans out — or one whose declared reference
#: (`refs.id_field_for_action`) arrived empty while an undeclared key came with it: the reference went where the act
#: does not read, and its own fallback (the focus, «not found») would answer for it (INI-083 H5b).
#: That scope is the funnel's, which a widget's own screen shares; at a MODEL's door (`model_keys`) a field is refused on
#: every act: an act's code may read a key it does not declare, and that key escapes its type (a coded day in `start`).
UNDECLARED_SCOPE = {VALUE_UNKNOWN: "every act", DAY_MISMATCH: "every act", FIELD_UNKNOWN: "irreversible or no ref"}
MODEL_FIELD_SCOPE = "every act"
#: Keys the ENGINE puts on a call, never the model's: the order's name, a composer's ref, the exit door's citation, the
#: errand's own sheet and who wrote a row (stamped on a worker's write, `nucleo/cli/worker_api_exec`).
_ENGINE_KEYS = frozenset({ORDER_REF, "ref", "confirmed_by", "sheet", "writer"})


def _spec_strict(widget_id: str, action: str) -> dict:
    """The declared spec, `{}` when the action is simply not declared — and RAISES when it could not be
    read at all. The distinction is the whole point (V2-710 T0.3): `_spec` collapses «this widget declares
    no such action» and «I could not look» into the same empty dict, and `guard` treats an empty spec as
    «nothing to protect». So a runtime that throws — not loaded yet, a malformed manifest — used to read as
    a harmless action and the destructive call went through with its selector empty."""
    from . import runtime
    return ((runtime.get(widget_id) or {}).get("actions") or {}).get(action) or {}


def _spec(widget_id: str, action: str) -> dict:
    """The tolerant read, for callers that only decorate (menus, modes). The GUARD uses the strict one."""
    try:
        return _spec_strict(widget_id, action)
    except Exception:  # noqa: BLE001
        return {}


def is_destructive(spec: dict | None, name: str = "") -> bool:
    """Does running this action REMOVE something? Explicit `confirm` counts; a view action never does."""
    spec = spec if isinstance(spec, dict) else {}
    if spec.get("view") is True:
        return False
    if spec.get("confirm") is True or spec.get("irreversible") is True:
        return True
    # The NAME only — never the prose. Measured on the whole catalog the day this shipped: reading the
    # description's own clause dragged in `not_now` («no la quita»), `filter_list` («q vacío quita el
    # filtro»), `create_playlist` («lista vacía») and `read` («quita el no-leído»), none of which removes a
    # thing. An action's name is the contract; its sentence is guidance about it.
    return bool(_DESTRUCTIVE_RE.search(str(name or "").replace("_", " ")))


def names_a_removal(text: str) -> bool:
    """Does this SENTENCE name a removal, in the widget layer's own closed vocabulary?

    The public accessor for `_DESTRUCTIVE_RE` (V2-711 T0.2). `is_destructive` answers about a declared
    ACTION; this answers about a free sentence — the question an auditor asks when it compares
    what the operator said against what `done_ops` already recorded. It deliberately reads THIS module's
    vocabulary: the op that ran was stamped by the rules here, so the reader that has to agree with it is
    this one."""
    return bool(_DESTRUCTIVE_RE.search(str(text or "").replace("_", " ")))


def selector_for(widget_id: str, action: str, spec: dict | None = None) -> str:
    """The payload key that names WHICH item the action acts on, or "" when the action declares none or
    declares it optional. Read from the manifest, the way `refs` reads it — never guessed from a verb."""
    spec = spec if isinstance(spec, dict) else _spec(widget_id, action)
    payload = spec.get("payload")
    if not isinstance(payload, dict) or not payload:
        return ""
    key = ""
    try:
        from . import refs
        key = str(refs.id_field_for_action(widget_id, action) or "")
    except Exception:  # noqa: BLE001
        key = ""
    if not key or key not in payload:
        key = next(iter(payload))
    # V2-708: the SAME reader `refs.resolve` uses. These two functions disagreeing about the same manifest is
    # how the agenda ended up with a door that demanded `title` and a resolver that said the action had no
    # selector at all — one answer, in one place.
    try:
        from . import refs as _r
        if _r.selector_is_optional(widget_id, action, key):
            return ""
    except Exception:  # noqa: BLE001
        pass
    return key


def _options(widget_id: str, field: str) -> list[str]:
    try:
        from . import refs
        rows = refs._ref_index(widget_id)
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for r in rows or []:
        if str(r.get("field") or "") != field:
            continue
        label = str(r.get("label") or "").strip()
        hint = str(r.get("hint") or "").strip()
        if label:
            out.append(f"{label} ({hint})" if hint else label)
        if len(out) >= _MAX_OPTIONS:
            break
    return out


def _spoken(menu: str, field: str = "") -> str:
    """The refusal the operator HEARS, from the language table (the `agenda._spoken` shape, V2-689)."""
    field = field or ("widget_selector_missing" if menu else "widget_selector_missing_bare")
    try:
        from i18n import langs as _langs
        text = str(getattr(_langs.spec(), field, "") or "")
    except Exception:  # noqa: BLE001
        text = ""
    if not text:
        try:
            from dataclasses import fields as _fields
            from i18n.langs import LangSpec as _LS
            text = str(next(f.default for f in _fields(_LS) if f.name == field))
        except Exception:  # noqa: BLE001
            text = "?"
    return text.replace("{options}", menu)


# ── the payload the manifest DECLARES vs the payload the model SENDS (V2-705) ───────────────────────────
# Measured 2026-09-15 20:32, driving the meeting workflow by hand: the model called `mensajeria.send_to`
# with `{"contact": "Kryptonite", "message": "…", "objective": "…"}`. The manifest declares `text`, the
# door refused «no me ha llegado el mensaje», and the message never left — over a payload that carried
# the message, spelled with a synonym. `resolve_target` already tolerated two of these by hand (`to` for
# `contact`, `platform` for `channel`) and that is the tell: the tolerance was being written one door at a
# time, so every door that had not paid for its own incident still lost the call.
#
# So it lives HERE, at the single funnel, for every widget and every caller. The rule refuses to guess:
#   · the target key must be DECLARED in that action's manifest payload (never invents a field);
#   · it must be missing or empty in the call (never overwrites what the model did send);
#   · the synonym must NOT itself be declared by that action (if an action declares both `text` and
#     `subject`, they mean two different things there and nothing is folded);
#   · and the table is a closed set of same-concept spellings, grown by MEASUREMENT, never by imagination.
# A fold is announced on the observer line like any other door decision — a rename that nobody can see is
# how a payload starts meaning something the operator never said.
_ALIASES: dict[str, tuple[str, ...]] = {
    "repeat": ("recurrence", "recurring", "rrule", "frequency", "repeats", "repetition"),   # a series' rule (agenda)
    "text": ("message", "msg", "body", "content", "mensaje", "texto", "note", "nota"),   # `note`: demo pass 52, E3
    "message": ("text", "msg", "body", "mensaje"),
    # `name` (demo run 2026-09-26: {"name": "Oscar", "platform": "telegram"} was refused «no recipient»)
    "contact": ("to", "recipient", "person", "who", "para", "destinatario", "name"),
    "channel": ("platform", "via", "canal"),
    "title": ("name", "label", "summary", "titulo", "título"),
    "name": ("title", "label", "nombre"),
    "query": ("q", "search", "term", "busqueda", "búsqueda"),
    "url": ("link", "href", "address", "enlace"),
    "item": ("ref", "reference", "target"),
    "date": ("day", "fecha", "dia", "día"),
    # its twin, and the view a day field also names (`show_day`): {date: …} was refused «it takes {day, anchor}» while
    # the handler read `date` itself (V2-967 C3); {view: 'month'} measured in V2-639
    "day": ("date", "fecha", "dia", "día", "view", "mode", "vista"),
    "time": ("hour", "startTime", "hora"),
    "startTime": ("time", "hour", "hora"),
    # the END had its twin (`newEndTime`) and the START did not: «Move it 30 minutes later» stretched the
    # meeting instead of moving it (demo run, 2026-09-26)
    "newTime": ("newStartTime", "new_start_time", "newStart"),
    # demo pass 134 (2026-10-15), C2: find_free {afterTime: "16:00", duration: 45} — both ignored, the whole day
    # came back and the reply offered 3:00 over the 3-4 meeting
    "from": ("afterTime", "after_time"),
    "duration_min": ("duration", "minutes", "durationMin", "duration_minutes"),
    # sandbox pass 9 (V2-950 S0): a worker sent a timed WhatsApp as {"when": "2026-11-28 10:12"} — asked with no time
    "at": ("when",),
    "when": ("at",),             # its twin (INI-083 #651): a reminder's `at` is its declared `when`, checked as a day
    "reason": ("why",),          # the errand's call-off reads both (`errands.book.meeting_act`)
    # V2-950 §3: «vacía la lista compras» asked as {name} and again as {list} was two acts, so two questions
    "list": ("name", "listId"),
}


def _declared(widget_id: str, action: str) -> dict:
    payload = _spec(widget_id, action).get("payload")
    return payload if isinstance(payload, dict) else {}


def _declares_a_list(described) -> bool:
    """Does the manifest describe this field as a LIST? (`"places": "list of {name, address, note, url}"`)"""
    if isinstance(described, list):
        return True
    d = str(described or "").strip().lower()
    return d.startswith(("list", "array", "[")) or " list of " in f" {d}"


def _unstring_lists(declared: dict, pl: dict) -> dict:
    """A field the manifest declares as a LIST that arrived as the TEXT of a JSON list, decoded.

    Demo pass 76 (2026-10-03), W1: «put griffith observatory, mount baldy and the getty on a map» sent
    `places` as the string '[{"name": "Griffith Observatory"…}, …]'. The map took the whole string as ONE place,
    pinned one marker, and «highlight the second one» failed with «say its number on the map (1-1)» — while the
    model said «Highlighted Mount Baldy». Passes 73 and 75 sent a real list; the model chooses the encoding per
    call, so the door accepts both. Only a declared list field, and only text that parses as a JSON list."""
    import json as _json
    out = {}
    for key, described in declared.items():
        val = pl.get(key)
        if not isinstance(val, str) or not _declares_a_list(described):
            continue
        txt = val.strip()
        if not (txt.startswith("[") and txt.endswith("]")):
            continue
        try:
            parsed = _json.loads(txt)
        except ValueError:
            continue
        if isinstance(parsed, list):
            out[key] = parsed
    return out


def action_payload(wid: str, action: str, payload: dict | None) -> dict:
    """The live and draft doors resolve aliases before converting declared types."""
    from . import field_types
    return field_types.coerce(wid, action, fold_aliases(wid, action, payload))


def fold_aliases(widget_id: str, action: str, payload: dict | None) -> dict:
    """The same call with the model's synonyms renamed to the keys the manifest declares — and a declared list
    that arrived as JSON text, decoded (`_unstring_lists`). Never raises, never invents a field, never overwrites
    one that arrived filled. Returns the payload unchanged when there is nothing to fold (the overwhelming
    majority of calls)."""
    pl = payload if isinstance(payload, dict) else {}
    try:
        declared = _declared(str(widget_id or "").strip().lower(), str(action or "").strip())
        if not declared:
            return pl
        decoded = _unstring_lists(declared, pl)
        if decoded:
            pl = {**pl, **decoded}
        folded: dict = {}
        for key in declared:
            if str(pl.get(key) if pl.get(key) is not None else "").strip():
                continue                      # the model sent it — its word wins over any synonym
            for alt in _ALIASES.get(key, ()):
                if alt in declared or alt == key:
                    continue                  # this action gives `alt` its own meaning
                val = pl.get(alt)
                if val is not None and str(val).strip():
                    folded[key] = val
                    break
        folded.update(_fold_text_field(widget_id, action, declared, {**pl, **folded}))
        if (moved := _bare_id(widget_id, action, declared, {**pl, **folded})):
            folded.update(moved)
            pl = {k: v for k, v in pl.items() if k != "id"}      # renamed, not copied: the act reads its own key
        if not folded:
            return pl
        try:
            from voice.observer import emit as _emit
            _emit("widget", "\U0001fa79 payload con sinónimos → renombrado al manifiesto",
                  extra={"id": widget_id, "action": action, "folded": ", ".join(sorted(folded))})
        except Exception:  # noqa: BLE001
            pass
        return {**pl, **folded}
    except Exception:  # noqa: BLE001
        return pl


def _bare_id(widget_id: str, action: str, declared: dict, pl: dict) -> dict:
    """A bare `id`, no id of the act filled: the reference its manifest declares (`ref`, never a key by its
    suffix; with none it stays as it came) (V2-980-T13). The same value as that reference: said once; a different
    one is refused at the door; an exact identity only, never a title; an act that declares `id` is as it came."""
    bare = pl.get("id")
    if "id" in declared or bare is None or not str(bare).strip() or isinstance(bare, (dict, list)):
        return {}
    from . import refs
    key = refs.ref_spec(widget_id, action)["key"]      # the act's DECLARED reference only, never a key's suffix
    if not key or key == "id" or key not in declared:
        return {}
    if str(pl.get(key) if pl.get(key) is not None else "").strip():      # the same identity twice: one stays
        return {key: pl[key]} if str(pl[key]).strip() == str(bare).strip() else {}
    if any(str(k).lower().endswith(("id", "ids")) and str(pl.get(k) if pl.get(k) is not None else "").strip()
           for k in declared):
        return {}
    return {key: bare}


def _fold_text_field(widget_id: str, action: str, declared: dict, pl: dict) -> dict:
    """The action's declared FREE-TEXT field, filled from the one undeclared field that carries text.

    Measured 2026-10-27 (docs-single-recipe-not-a-list__es): «Dame la receta de la carbonara» — the model wrote the
    whole recipe into `documento:show {title, content}`. The action declares its text as `body`
    (`"text_field": "body"`), `content` is declared nowhere, and the sheet opened EMPTY: «Te la abro» over nothing,
    then a worker spent minutes rewriting what had just been dropped. The alias table above is a word list and only
    shrinks; this rule reads no words. An action that names its text field, that field empty, and exactly ONE
    undeclared field holding text: that text is the field's. Two candidates is ambiguity and nothing moves."""
    try:
        field = str(_spec(widget_id, action).get("text_field") or "").strip()
    except Exception as e:  # noqa: BLE001 — an unreadable declaration folds nothing, and says so
        from loguru import logger
        logger.debug(f"contract: text_field of {widget_id}:{action} unreadable — {e!r}")
        field = ""
    if not field or str(pl.get(field) if pl.get(field) is not None else "").strip():
        return {}
    loose = [k for k, v in pl.items() if k not in declared and isinstance(v, str) and v.strip()
             and not _names_an_action(widget_id, k)]
    return {field: pl[loose[0]]} if len(loose) == 1 else {}


def _names_an_action(widget_id: str, key: str) -> bool:
    """A key NAMING an action of the same card is that action's word (`show {"goto": …}`), never another's text."""
    from . import runtime
    return str(key) in ((runtime.get(str(widget_id or "").strip().lower()) or {}).get("actions") or {})


def fills_no_slot(widget_id: str, action: str, payload: dict | None) -> bool:
    """The call, its synonyms folded, carries keys and fills none of its act's slots: `unfilled`, asked before the act."""
    from .empty_act import what_it_fills
    return unfilled(widget_id, action, what_it_fills(_spec(widget_id, action)), fold_aliases(widget_id, action, payload)) is not None


def _filled(value) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None and not (isinstance(value, (list, dict, tuple)) and not value)


def unfilled(widget_id: str, action: str, spec: dict, payload: dict | None) -> dict | None:
    """The refusal for a call that carries keys of its own and fills NONE of the slots its act declares; None
    otherwise. An EMPTY call is not this rule's: `filter_list {}` clears a filter, `read {}` reads the newest — that
    stays the handler's business, as before. One declared slot filled and the call is the handler's too. Applied
    AFTER the act, only when the card did not change (`widgets/empty_act.py`): handlers read undeclared keys too."""
    declared = spec.get("payload") if isinstance(spec.get("payload"), dict) else {}
    pl = payload if isinstance(payload, dict) else {}
    sent = [k for k, v in pl.items() if not str(k).startswith("_") and _filled(v)]
    if not declared or not sent or any(_filled(pl.get(k)) for k in declared):
        return None
    unmet = [k for k, v in declared.items() if not _OPTIONAL_RE.search(str(v))] or list(declared)
    return {"ok": False, "error": SLOTS_UNFILLED, "widget": widget_id, "action": action, "unmet": unmet,
            "sent": sent, "message": _spoken("", "widget_slots_unfilled"),
            "detail": (f"`{action}` on `{widget_id}` takes {{{', '.join(declared)}}}; the call sent "
                       f"{{{', '.join(sent)}}} — none of its slots. Nothing was done.")}


def _ref_empty(widget_id: str, action: str, declared: dict, pl: dict) -> bool:
    """Does this act declare the key that names WHICH row it acts on, and did it (and its declared plural) arrive empty?
    Unread raises into `guard`, whose one rule decides (closed for what removes, open for the rest)."""
    from . import refs
    key = str(refs.id_field_for_action(widget_id, action) or "")
    keys = [k for k in (key, key + "s") if k in declared]
    return bool(keys) and not any(_filled(pl.get(k)) for k in keys)       # an empty list names no row


def undeclared(widget_id: str, action: str, spec: dict | None, payload: dict | None, field_scope: str = "") -> dict | None:
    """The refusal for a call that names something its act does not declare — a value outside a field's declared set,
    or a field it neither declares nor folds as a synonym (`_ALIASES`; the engine's own keys aside) — each rule over
    the acts `UNDECLARED_SCOPE` gives it. One shape, one spoken line naming the field and its values when it has a set,
    so the caller calls again right; nothing is asked or done until then. `field_scope` overrides the field rule's
    scope (a model's door, `model_keys`). None otherwise."""
    from . import field_types
    pl, spec = (payload if isinstance(payload, dict) else {}), (spec if isinstance(spec, dict) else {})
    declared = spec.get("payload") if isinstance(spec.get("payload"), dict) else {}
    irreversible = is_destructive(spec, action) or spec.get("always_leaves") is True or spec.get("fans_out") is True
    known = set(declared) | {a for k in declared for a in _ALIASES.get(k, ())} | _ENGINE_KEYS \
        | field_types.screen_keys(spec) | set(spec.get("types") or {})   # its screen's keys pass (its model door refuses them); a typed key is declared
    extra = sorted(str(k) for k in pl if not str(k).startswith("_") and k not in known)
    if (bad := field_types.unknown_value(widget_id, action, payload)):
        error, (field, values) = VALUE_UNKNOWN, bad
        detail = f"`{field}` takes one of {{{', '.join(values)}}}; «{pl.get(field)}» is none of them"
    elif (off := field_types.day_mismatch(widget_id, action, payload)):
        (field, code, date, real), values, error = off, [], DAY_MISMATCH
        detail = f"`{field}` «{pl.get(field)}»: {date} is a {real}, not a {code} — {field_types._day_help(code, date)}"
    elif spec and extra and {"every act": True, "irreversible": irreversible, "irreversible or no ref":
                             irreversible or _ref_empty(widget_id, action, declared, pl)}.get(
                                 field_scope or UNDECLARED_SCOPE[FIELD_UNKNOWN]):
        error, field, values = FIELD_UNKNOWN, extra[0], []
        detail = f"it takes {{{', '.join(declared)}}}: «{', '.join(extra)}» is none of them nor a synonym of one"
        if (there := _takes_it(widget_id, action, field)):      # measured: a yearly rule sent to a one-off notice
            detail += f"; {', '.join(there)} of this widget takes it — what he asked may be that act"
    else:
        return None
    return {"ok": False, "error": error, "field": field, **({"values": list(values)} if values else {}),  # what it
            **({"fields": sorted(declared)} if error == FIELD_UNKNOWN else {}),       # takes: corrected in one step
            "widget": widget_id, "action": action,
            **({} if error == DAY_MISMATCH else {     # a day to correct: the caller calls again, nothing is said
                "message": _spoken(f" ({', '.join(values)})" if values else "", "widget_undeclared").replace("{field}", field)}),
            # a day to correct ends with its own rule (correct his unsaid half, or ask him which): no «call again» over it
            "detail": f"`{action}` on `{widget_id}`: {detail}"
                      f"{'' if error == DAY_MISMATCH else ' — call again with what it declares'}. Nothing was done."}


def _takes_it(widget_id: str, action: str, field: str) -> list[str]:
    """The OTHER actions of this widget that declare `field`, or a field it is a synonym of (`_ALIASES`)."""
    from . import runtime
    acts = (runtime.get(str(widget_id or "").split("::", 1)[0]) or {}).get("actions")
    out = []
    for name, spec in (acts.items() if isinstance(acts, dict) else []):
        pl = spec.get("payload") if isinstance(spec, dict) and isinstance(spec.get("payload"), dict) else {}
        if name != action and any(field == k or field in _ALIASES.get(k, ()) for k in pl):
            out.append(name)
    return out[:3]


def unknown_act(widget_id: str, action: str) -> dict | None:
    """The refusal for an act the widget does not declare, or None. A name its manifest does not hold never reaches
    its `apply_action`: whatever the widget did with it went back as done (a name kept from before a rename ran
    nowhere and read as success). It names the acts the widget declares, so the caller calls again right. The
    generic data door (`rows.*`) resolves to a declared act and passes; a widget the engine does not know is left
    to the run's own answer. Never raises."""
    wid, act = str(widget_id or "").strip().lower(), str(action or "").strip()
    try:
        from . import runtime
        man = runtime.get(wid)
    except Exception:  # noqa: BLE001 — `guard` right after judges a runtime it could not read
        return None
    if act.startswith("rows.") or not isinstance(man, dict):
        return None
    acts = man.get("actions") if isinstance(man.get("actions"), dict) else {}
    if act in acts:
        return None
    try:
        from i18n import langs as _langs
        said = str(_langs.words("contract.act_unknown", default="") or "")
    except Exception:  # noqa: BLE001
        said = ""
    return {"ok": False, "error": ACT_UNKNOWN, "widget": wid, "action": act, "outcome": "not_run",
            "actions": sorted(acts), "message": said,
            "detail": f"`{wid}` declares no act `{act}` — nothing was done; its acts: {', '.join(sorted(acts))}"}


def guard(widget_id: str, action: str, payload: dict | None) -> dict | None:
    """The refusal for this call, or None when the call may proceed. Never raises.

    FAILS CLOSED for anything destructive (V2-710 T0.3). This whole body used to sit under
    `except Exception: return None`, and `server_api` wrapped the CALL in a second `try/except: pass`, so
    any error inside `_spec`, `selector_for` or `_options` — a malformed manifest, a `refs` import that
    throws, a runtime not yet loaded — meant «proceed»: the destructive action then ran with its selector
    empty, which is exactly the pre-V2-705 state that sent 147 DELETE requests to the operator's real
    calendar, only now in silence. The guard that protects the data was the one that failed open.

    The direction is the one `show_request_blocks_data_action` already chose in this same module, with the
    right argument: a show that does nothing is a smaller failure than a mutation nobody asked for. A
    non-destructive action is still let through on error — refusing every read because the contract had a
    bad day is a different kind of broken, and there is nothing to protect there."""
    wid = str(widget_id or "").strip().lower()
    act = str(action or "").strip()
    try:
        spec = _spec_strict(wid, act)
        if (unknown := undeclared(wid, act, spec, payload)) is not None and unknown["error"] in (VALUE_UNKNOWN, DAY_MISMATCH):
            return unknown                       # a value outside its set: first; a field, once the selector rule passed
        if not spec or not is_destructive(spec, act):
            return unknown
        field = selector_for(wid, act, spec)
        if not field:
            return unknown
        pl = payload if isinstance(payload, dict) else {}
        # …or its DECLARED plural sibling (`item` → `items`, V2-756): «remove the second one» sent `items: "2"`
        # and was refused as naming nothing (V2-781).
        for key in (field, field + "s") if field + "s" in (spec.get("payload") or {}) else (field,):
            if str(pl.get(key) if pl.get(key) is not None else "").strip():
                return unknown
        options = _options(wid, field)
        menu = ("; ".join(options[:5])) if options else ""
        return {
            "ok": False,
            "error": SELECTOR_MISSING,
            **ASKS_WHICH,
            "field": field,
            "widget": wid,
            "action": act,
            "options": options,
            # `message` is the speakable half (the turn's mouth, `reply.of_op`, says it) and comes from the language
            # table, never from a string written here (V2-676/V2-689); `error` is the diagnostic the model reads.
            "message": _spoken(menu),
            "detail": (f"`{act}` on `{wid}` needs `{field}` and it arrived empty — an empty selector never "
                       f"means «all of them»; ask which one" + (f" (options: {menu})" if menu else "") + "."),
        }
    except Exception as e:  # noqa: BLE001
        # The spec is what we failed to read, so the NAME is all we have left to judge by — and the name is
        # the contract (`is_destructive`'s own rule). If it removes something, refuse; otherwise proceed.
        try:
            destructive = is_destructive(None, act)
        except Exception:  # noqa: BLE001
            destructive = True          # even the fallback failed: the safe answer is the closed one
        if not destructive:
            return None
        return {
            "ok": False,
            "error": GUARD_ERROR,
            "widget": wid,
            "action": act,
            "message": _spoken("", "widget_guard_error"),
            "detail": (f"the contract for `{act}` on `{wid}` could not be evaluated ({type(e).__name__}: {e}), "
                       f"and the action removes something — refused rather than run unchecked."),
        }


def model_keys(widget_id: str, action: str, payload: dict | None) -> dict | None:
    """The refusal for a MODEL's call that names a field its act does not declare, on any act — or None. Silent: the
    detail lists what the act takes and the caller calls again; nothing is said to him. A widget's own screen never
    passes here (`guard` keeps the funnel's scope). Never raises; an unread declaration proceeds."""
    from . import field_types
    if field_types._HIS_HAND.get():      # the call his hand wrote (`his_hand`): what the funnel took from him is his
        return None
    wid, act = str(widget_id or "").strip().lower(), str(action or "").strip()
    try:
        got = undeclared(wid, act, _spec_strict(wid, act), payload, MODEL_FIELD_SCOPE)
    except Exception as e:  # noqa: BLE001 — unread: the funnel's own rules still decide
        __import__("loguru").logger.debug(f"contract.model_keys unreadable for {wid}:{act} ({e!r})")
        return None
    return {k: v for k, v in got.items() if k != "message"} if got and got["error"] == FIELD_UNKNOWN else got


def would_refuse(widget_id: str, action: str, payload: dict | None) -> dict | None:
    """The refusal this call WOULD get, read before anyone is asked about it — None when it may be asked.

    A confirmation is a question about an act that will run on «yes». Measured on the operator's engine
    (2026-11-05): «send Raquel that we're waiting for her» became `reply` with no `n`, the card asked «Shall I send
    it?», he said yes, and only then the act refused for the empty selector — a yes to an act that could never run,
    and the send he ordered never happened. So the gate asks the act first: the contract's selector rule (`guard`)
    and the widget's own dry reading, when its data module declares one (`would_refuse(action, payload)`: what the
    act itself would read, e.g. the draft a «send the draft» names). Never raises; an unreadable check proceeds.
    The call is read with its synonyms folded, as the live door folds them (`fold_aliases`, as `exit_gate` already
    asks): asked raw before `_dispatch`, a model's synonym was refused for what the act would have taken (V2-980-T13).
    Folded only, never coerced: the model's own form is what `model_form` reads."""
    from . import field_types
    payload = fold_aliases(widget_id, action, payload)
    refusal = guard(widget_id, action, payload) or field_types.screen_key(widget_id, action, payload) \
        or model_keys(widget_id, action, payload) or field_types.model_form(widget_id, action, payload)   # a model's
    if refusal:
        return refusal
    try:
        from widgets import hooks
        got = hooks.call(str(widget_id or "").strip().lower(), "would_refuse", str(action or ""), dict(payload or {}),
                         wait=hooks.PASSING_S)              # NONE: the check proceeds, the act's own door decides
        return got if isinstance(got, dict) and got.get("ok") is False else None
    except Exception as e:  # noqa: BLE001
        __import__("loguru").logger.debug(f"contract.would_refuse unreadable for {widget_id}:{action} ({e!r})")
        return None
