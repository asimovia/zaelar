"""widgets/refs.py — resolving natural-language REFERENCES to items (V2-026).

The operator speaks natural language ("mark the daemon task done", "postpone the Reddit thing"); they do NOT know a
widget item's internal ids, and a fast model that tries to guess them INVENTS them (V2-026 bug: FlashBrain emitted
`done` with `taskId="09:00–11:00"` —the time range— instead of "t_daemon"). Solution: the model passes a
natural-language REFERENCE (`item`) and HERE it is resolved to the REAL id against the widget's LIVE items.

Widget contract (OPTIONAL, in its `data.py`):

    def ref_index() -> list[dict]:
        '''Voice-referenceable items: [{"id","label","field"[,"hint"]}]. `field` = the payload key that identifies
        that item in manifest actions (e.g. "taskId" for a task, "projectId" for a project). `label` = human text for
        matching the reference (task title, project name...). Optional `hint` = extra brief context (status, time...).'''

The field to fill is read from the OWN manifest: an action says which of its payload keys names an existing item
with `"ref": "<key>"`, and failing that the V2-026 convention applies (a key whose name ends in `id`: agenda
`done`→{"taskId":...}, `drop_project`→{"projectId":...}). The reference is resolved ONLY against items whose
`field` matches that field → "discard the Atlas project" (`drop_project`→`projectId`) points to the PROJECT,
not to the "Atlas review" task. Stdlib fuzzy matching (token overlap + difflib), accent-insensitive. Returns an
AMBIGUITY/NO-MATCH signal instead of guessing (better to ask than act on the wrong item).
"""
from __future__ import annotations

import difflib
import re
import threading
import unicodedata

from nucleo import runtime_ids as _ids

from . import numbers_said, ref_day, runtime
from .directory import one_per_spelling


def _norm(s: str) -> str:
    """One spelling of a name in ANY script: casefolded, without diacritics, letters and digits of every alphabet kept
    and everything else a space (a Cyrillic, Greek, Arabic or CJK label is a name, never empty)."""
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[\W_]+", " ", s).split())


_STOP = set("el la los las un una de del en al a y o que con para por mi tu su lo se me the a an of to my "
            "tarea tareas cita citas item proyecto la de lo eso esa ese esta este cosa asunto".split())


def _ref_index(widget_id: str) -> list[dict]:
    try:
        from widgets import hooks
        base, _, sheet = widget_id.partition("::")
        idx = hooks.call(base, "ref_index", wait=hooks.PASSING_S, **({"sheet": sheet} if sheet else {}))    # NONE: it publishes no rows
        if idx is not hooks.NONE:
            # `label` is required too: a row without one cannot be referenced by voice, cannot be listed, and
            # would make `resolve()` break its own «NEVER raises» promise (KeyError in the exact-title pass and
            # in every candidates list).
            return [i for i in idx if isinstance(i, dict) and i.get("id") and i.get("field") and i.get("label")]
    except Exception:
        pass
    return []


def _unpublished_goes_through(ref: str, payload: dict, field: str, idx: list):
    """A key the index publishes no rows for (`errand_id`, `calendarId`, `videoId`, a playlist `open_view` names by
    `id`) is the widget's own to read: it goes through as given, or as the reference names it. The old reading asked
    «¿a cuál te refieres?» on every such call (V2-834 T06) — and, once `widget_action` resolved, on valid ones."""
    if idx:
        return None
    named = (ref or "").strip()
    return RefResult(True, {**payload, field: named} if named else payload)


def _his_words_go_through(payload: dict, field: str, ref: str, order: str) -> "RefResult":
    """A widget that publishes no index resolves its own items: the empty selector carries his words (the ref, or
    his sentence) to it, and an id the model already put there stays."""
    if not str(payload.get(field) or "").strip():
        words = (ref or "").strip() or (order or "").strip()
        if words:
            payload[field] = words
    return RefResult(True, payload)


def _exposes_ref_index(widget_id: str) -> bool:
    """Does this widget PUBLISH its items? (to distinguish "empty" from "does not publish" — see items_line)."""
    return __import__("widgets.hooks", fromlist=["x"]).has(widget_id, "ref_index")


def ref_spec(widget_id: str, action: str) -> dict:
    """What the action declares about the row it acts on (INI-083 H5), its `ref`: the payload `key` that names it,
    whether that key is `open` (a row of the widget OR words the widget resolves itself — a destination, a passage)
    and whether it is `optional` (the action runs without naming one). `"ref": "<key>"` is a closed, required key."""
    try:
        spec = ((runtime.get(widget_id) or {}).get("actions") or {}).get(action) or {}
    except Exception:  # noqa: BLE001
        spec = {}
    return spec_of(spec)


def spec_of(spec) -> dict:
    """`ref_spec` read off one action's spec as its manifest declares it — also for a folder not in the catalog (the
    check reads a draft): the one place the two declarations are parsed."""
    r = spec.get("ref") if isinstance(spec, dict) else None
    if isinstance(r, dict):
        return {"key": str(r.get("key") or "").strip(), "open": r.get("open") is True, "optional": r.get("optional") is True}
    return {"key": str(r or "").strip() if isinstance(r, str) else "", "open": False, "optional": False}


def selector_is_optional(widget_id: str, action: str, key: str = "") -> bool:
    """Does this action RUN without naming an item? Its `ref` declares it (`"optional": true`) — never read off the
    prose of its payload. `contract.selector_for` calls it too: one reader, one answer (V2-708)."""
    declared = ref_spec(widget_id, action)
    k = key or id_field_for_action(widget_id, action) or ""
    return declared["optional"] and bool(k) and k == (declared["key"] or id_field_for_action(widget_id, action))


def _collection_id_field(widget_id: str, action: str, payload: dict) -> str | None:
    """The id key of a COLLECTION this action mutates in place, when the collection declares it (V2-708).

    A widget declares its rows once, at the top of its manifest:

        "collections": {"meetings": {"id": "title", "via": {"delete": "cancel_meeting",
                                                            "patch": "update_meeting",
                                                            "put": "add_meeting"}}}

    That `id` IS the answer to «which payload key names an existing row», and it is STATIC — the objection
    that sank reading it from `ref_index()` (an empty list publishes no rows) does not apply to a
    declaration. Only the verbs that touch a row that ALREADY exists count: `put`/`post` CREATE one, and
    resolving their key against the live index would make `add_meeting` refuse every appointment whose title
    is new — the opposite defect, and a louder one.
    """
    try:
        cols = (runtime.get(widget_id) or {}).get("collections") or {}
        for col in cols.values():
            if not isinstance(col, dict):
                continue
            key = str(col.get("id") or "").strip()
            if not key or key not in payload:
                continue
            via = col.get("via") if isinstance(col.get("via"), dict) else {}
            if action in [v for k, v in via.items() if str(k).lower() not in ("put", "post")]:
                return key
    except Exception:  # noqa: BLE001
        pass
    return None


def id_field_for_action(widget_id: str, action: str) -> str | None:
    """Payload key for this action that identifies an existing item, read from the manifest. None if the action
    does not operate on a preexisting item (e.g. `add_meeting`, which CREATES one) → there is nothing to resolve.

    THREE ways to say it, each added by an incident:

    1. `"ref": "<payload key>"` DECLARED in the action spec — the only one that works on an empty list.
    2. Failing that, the V2-026 convention: a payload key whose name ends in 'id' (`taskId`, `projectId`, `chatId`).
       The suffix alone was a NAMING assumption: `youtube` declares `play_item {item}` and publishes `field: "item"`
       (V2-465), so this answered None and the widget got an EMPTY payload — «show me the first one, start it» →
       «I can't find that video in the list» over a list of five (session `abe9942b`).
    3. Failing both, the `id` a `collections` entry declares for the rows this action mutates in place
       (`_collection_id_field`, V2-708): five `cancel_meeting {}` for «the Dentist appointment on Thursday the 17th»,
       while the same manifest already said `collections.meetings.id == "title"`.

    ⚠️ Never read from the widget's OWN `ref_index()` (the first V2-595 fix, caught by its test): that index is DATA,
    so an empty list would make the action unresolvable exactly when the widget is empty. What identifies an item
    is a property of the ACTION, so it belongs in the manifest, which is static.
    """
    try:
        spec = ((runtime.get(widget_id) or {}).get("actions") or {}).get(action) or {}
        payload = spec.get("payload")
        if not isinstance(payload, dict) or not payload:
            return None
        declared = ref_spec(widget_id, action)["key"]
        if declared and declared in payload:               # a `ref` naming a key the action does not take is noise
            return declared
        for k in payload:
            if str(k).lower().endswith("id"):
                return k
        return _collection_id_field(widget_id, action, payload)    # 3 · the collection's declared id (V2-708)
    except Exception:
        pass
    return None


# POSITION words: a CLOSED class, so resolving them is a lookup and not a judgement — the same shape as the
# four scroll directions of V2-591, never a verb table. `-1` is the last row. English pulls its weight here: the
# two labs speak different languages and «play the second one» is the same order.
# «una» is NOT here and must not come back: it is the indefinite article («pon una canción» asks for A song,
# not for song one) — `_STOP` already drops it, so an entry for it would be dead today and a wrong resolution
# the day someone "fixes" the filter.
_ORDINALS = {
    "primero": 0, "primera": 0, "primer": 0, "uno": 0, "first": 0,
    "segundo": 1, "segunda": 1, "dos": 1, "second": 1,
    "tercero": 2, "tercera": 2, "tercer": 2, "tres": 2, "third": 2,
    "cuarto": 3, "cuarta": 3, "cuatro": 3, "fourth": 3,
    "quinto": 4, "quinta": 4, "cinco": 4, "fifth": 4,
    "sexto": 5, "sexta": 5, "seis": 5, "sixth": 5,
    "septimo": 6, "septima": 6, "siete": 6, "seventh": 6,
    "octavo": 7, "octava": 7, "ocho": 7, "eighth": 7,
    "noveno": 8, "novena": 8, "nueve": 8, "ninth": 8,
    "decimo": 9, "decima": 9, "diez": 9, "tenth": 9,
    "ultimo": -1, "ultima": -1, "last": -1,
    # Counted FROM THE END, like «last» (use case `la-cola-de-video-con-palabras-imprecisas`, 2026-10-11: the Spanish
    # second-to-last word named no row and the move had no item). «second to last» is three words: `from_the_end` folds it.
    "penultimo": -2, "penultima": -2, "penultimate": -2,
    "antepenultimo": -3, "antepenultima": -3, "antepenultimate": -3,
    # English CARDINALS (demo pass 2026-09-28: «put on number five» was no number at all in an English
    # session). «one» stays out on purpose — «the red one» is not row 1 (`_POS_FILLER` drops it).
    "two": 1, "three": 2, "four": 3, "five": 4, "six": 5, "seven": 6, "eight": 7, "nine": 8, "ten": 9,
}


#: The English multi-word spellings of a from-the-end position, folded into the one word `_ORDINALS` reads.
_FROM_END_PHRASES = ((re.compile(r"\b(?:second|next)(?: to | )last\b"), "penultimate"),
                     (re.compile(r"\bthird(?: to | )last\b"), "antepenultimate"))


def from_the_end(norm: str) -> str:
    """`norm` (already `_norm`-ed) with «second to last» / «next to last» / «third to last» as one ordinal word."""
    for rx, word in _FROM_END_PHRASES:
        norm = rx.sub(word, norm)
    return norm


def from_end_index(word: str, n: int) -> "int | None":
    """0-based row a from-the-end word («last», «penúltimo») names in a list of `n`, else None."""
    pos = _ORDINALS.get(word)
    return n + pos if pos is not None and pos < 0 and n + pos >= 0 else None


def number_words() -> dict:
    """The spoken numbers this module understands, 1-BASED (the manifests' convention) — the one table every
    reader of «number three» / «the fifth» / «cinco» shares. «last» is a position, not a number: left out."""
    return {w: i + 1 for w, i in _ORDINALS.items() if i >= 0}


# Nouns that name the CONTAINER or the KIND of thing, never a particular one: «el primer VÍDEO de la LISTA»
# says nothing more than «the first one». Same idea as the generic nouns already in `_STOP` («tarea», «cita»,
# «proyecto»), kept separate because it must not weaken title matching — a title containing «vídeo» has to keep
# scoring on it. Measured live: with the card open, the model calls `play_item` with exactly this shape.
# «numero/number» is here too: «el número 3» is the position word's own label and says nothing beyond «the
# 3rd» — while a title that carries a number next to a content token («sinfonía número 9») keeps that token
# and still goes to the fuzzy matcher. «episodio/capítulo» are deliberately OUT: those nouns often carry
# numbering that is item IDENTITY, not list position («el episodio 12» may sit at row 3), and resolving it by
# position would play the wrong item — the exact failure V2-026 exists to prevent.
_POS_FILLER = set("video videos clip clips cancion canciones tema temas pista pistas track tracks song songs "
                  "lista listas playlist cola elemento elementos entrada entradas fila filas resultado "
                  "resultados foto fotos imagen imagenes mensaje mensajes list queue row rows result results "
                  "numero numeros number one ones thing things".split())


def positional(widget_id: str, action: str = "") -> bool:
    """May a reference to this widget be resolved BY POSITION («la tercera», «3»)? True unless the widget —or
    the action— declares `"positional": false`.

    This flag exists because V2-643 had no other way to say it (V2-708). The agenda deliberately declared NO
    `ref` on its meeting actions, and its test says why: position needs a VISIBLE anchor — the youtube list
    prints 1, 2, 3 beside its rows, no agenda view numbers anything, and «la tercera» over an unnumbered
    calendar would cancel an appointment nobody named. But the same absence also meant
    `id_field_for_action` answered None, so `resolve` threw away every reference the model gave and
    dispatched an empty payload: five `cancel_meeting {}` in one measured session. One declaration was
    carrying two unrelated decisions — WHICH KEY names a row, and WHETHER counting rows is meaningful — and
    the widget could not have the first without the second. Now it can.

    ⚠️ THE ACTION DECIDES OVER ITS WIDGET, in both directions (V2-747). This used to read «False anywhere
    wins», and that made a card that numbers HALF of itself unsayable: the agenda declares
    `positional: false` for the reason above — no calendar view numbers an appointment — and V2-744 then gave
    it a TASKS section that prints 1, 2, 3 beside every row and a manifest that documents «su número en la
    lista («2»)» on five actions. Measured in session 16a39050: «modifica la tarea número tres» over three
    numbered tasks he was looking at, answered with «No tengo claro a cuál te refieres». One flag was again
    carrying two decisions, this time for two halves of one card — so the specific declaration wins over the
    general one, and the widget-level flag stays the DEFAULT it always was for every action that is silent.
    """
    try:
        man = runtime.get(widget_id) or {}
        spec = (man.get("actions") or {}).get(action) or {}
        if isinstance(spec.get("positional"), bool):
            return spec["positional"]
        if man.get("positional") is False:
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


def _position_ref(query: str, n: int) -> "int | None":
    """Index in the published list for a reference that is PURELY about position («the first one», «the last
    one», «3»), or None to let the fuzzy matcher decide (V2-595).

    Two shapes, and both were unreachable before: a BARE INDEX («1») is the primary interface every manifest
    documents («número 1-N o texto del título») and `_score` drops it on the floor — it discards tokens of three
    characters or fewer, so a digit scores 0 and comes back `no_match`; and an ORDINAL («el primero») matches no
    title, which is the exact phrase the operator used in the session that measured this.

    NARROW on purpose: once stop words and CONTAINER nouns are gone, the position word has to be all the
    reference carries. «el primer vídeo de la lista» says nothing but «the first one» — measured live, it is
    the exact shape the model produces — while «el primer episodio de Artemis» keeps a real content token, so
    it falls through to the fuzzy matcher and the title that matches can still win it.
    """
    if n <= 0:
        return None
    toks = [t for t in from_the_end(query or "").split() if t not in _STOP and t not in _POS_FILLER]
    if len(toks) != 1:
        return None
    t = toks[0]
    # 1-based, as every manifest declares it. The digit may carry an ordinal suffix: «3º»/«1ª» reach us as
    # «3o»/«1a» (NFKD decomposes the indicator into a letter before `_norm` strips anything), and typed
    # «2nd»/«3ro» count the same. The suffix set is closed and only ever follows digits, so it collides with
    # no word.
    m = numbers_said.DIGIT_ORD.fullmatch(t)
    if m:
        i = int(m.group(1)) - 1
        return i if 0 <= i < n else None
    pos = _ORDINALS.get(t)
    if pos is None:
        return None
    if pos < 0:
        return from_end_index(t, n)
    return pos if pos < n else None


def _pos_token(toks: list[str]) -> "tuple[int, list[str]] | None":
    """`(number, the tokens that are NOT the number)` for a reference that carries a position word, else None.

    1-based as every manifest declares it, and it accepts the same three spellings `_position_ref` does: a
    bare digit, a digit with an ordinal suffix («3º» arrives as «3o»), and a word («tres», «third»). Only ONE
    may appear — two numbers in a reference is not a position, it is a title.
    """
    found, rest = None, []
    for t in toks:
        m = numbers_said.DIGIT_ORD.fullmatch(t)
        # A DIGIT IS ALREADY THE PRINTED NUMBER; a WORD comes out of `_ORDINALS`, which is 0-based because
        # its other reader indexes a list with it. Mixing the two conventions here made «la tarea número
        # tres» resolve to the row numbered 2 — the one place where being off by one is indistinguishable
        # from working, since both rows exist.
        n = int(m.group(1)) if m else (None if _ORDINALS.get(t) is None else _ORDINALS[t] + 1)
        if n is None or n < 1:                        # «el último» has no printed number to look up
            rest.append(t)
            continue
        if found is not None:
            return None
        found = n
    return None if found is None else (found, rest)


def position_index(ref: str, n: int) -> "int | None":
    """The PUBLIC name of `_position_ref`, for a widget that resolves its own items (V2-677).

    `widgets/imagenes/data.py::_resolve` matched a spoken reference against the TITLE and the SITE and
    nothing else, so «la primera», «the first one», «el tercero» and «the last one» all resolved to
    NOTHING — in either language — while a bare digit worked. Measured live 2026-09-11 (session e896f596):
    the operator asked for one of six pictures and `select` answered «dime cuál: un número o parte del
    título» over a set whose titles were all news headlines.

    A widget that owns its own resolution (because it resolves against data the generic path cannot see)
    still has no reason to own POSITION, which means the same thing everywhere. Exported rather than
    copied: a second ordinal table is how the two would come to disagree.
    """
    return _position_ref(_norm(ref or ""), n)


def _covered(needles: list[str], hay: list[str]) -> float:
    """Fraction of `needles` that `hay` accounts for — exact, substring, or a close typo."""
    if not needles:
        return 0.0
    hits = 0.0
    for t in needles:
        # A substring counts only when the shorter side is a real word: a lone initial in a label («Rebecca H»,
        # «Caroline N Farhat», «uno-e») sat INSIDE «rowan», so over 2,693 synced contacts «Rowan» tied with
        # three strangers and came back ambiguous (demo pass INIT, 2026-09-28).
        if t in hay or any((t in h or h in t) and min(len(t), len(h)) >= 3 for h in hay):
            hits += 1
        elif difflib.get_close_matches(t, hay, n=1, cutoff=0.82):
            hits += 0.8
    return hits / len(needles)


def _coverage(ref_n: str, label_n: str) -> float:
    """The better of the two coverages, 0..1 — how much of the label he named, or of the reference the label
    accounts for. `_score` weighs it against the raw ratio; on its own it is the FLOOR an unnamed reference
    has to clear (see `resolve`)."""
    r_tokens = [t for t in (ref_n or "").split() if t not in _STOP and len(t) > 2]
    l_tokens = [t for t in (label_n or "").split() if t not in _STOP]
    if not r_tokens:
        return 0.0
    return max(_covered(r_tokens, l_tokens), _covered([t for t in l_tokens if len(t) > 2], r_tokens))


def _score(ref_n: str, label_n: str) -> float:
    """How well a spoken reference names this label. Coverage counts BOTH WAYS (V2-708).

    The one-way version divided by the length of the REFERENCE, so every extra word the operator said made
    the right row score LOWER. Measured: «the Dentist appointment on Thursday the 17th» against the label
    «Dentist» covers 1 of 4 reference tokens → 0.25·2 + 0.3 = 0.8, under the 1.0 floor → `no_match`, over an
    index that held exactly that appointment. Said plainly: the more precisely he identified it, the less
    likely it resolved — and «Dentist» alone worked. That is backwards.

    A label the reference CONTAINS WHOLE is a match, however much context came with it. So the other
    direction is measured too and the better of the two wins, which is also what keeps this from turning
    into a rule about dates or filler words: nothing here knows what «Thursday» is, only that the label was
    fully named.
    """
    if not ref_n or not label_n:
        return 0.0
    ratio = difflib.SequenceMatcher(None, ref_n, label_n).ratio()
    return _coverage(ref_n, label_n) * 2.0 + ratio            # token overlap weighs more than the raw ratio


# Result of reference resolution.
class RefResult:
    def __init__(self, ok, payload=None, needs=None, candidates=None, rows=None, more=0, kind=""):
        self.kind = kind                # `wrong_kind`: the kind the given id names
        self.ok = ok
        self.payload = payload          # payload updated with the real id (if ok)
        self.needs = needs              # 'ref' | 'ambiguous' | 'not_a_row' | 'no_match' when ok=False
        self.candidates = candidates or []   # candidate labels (to read out)
        self.rows = rows or []          # the same candidates as DATA for the calling model: {item, label, hint}
        self.more = more                # how many more rows the index holds beyond `rows`


def _qualified(rows: list[dict]) -> list[str]:
    """Candidate labels, each carrying its `hint` when the labels alone do not tell them apart («which one: New, New,
    New?» is not a question). EVERY candidate list goes through here (V2-710: «renovar el seguro del coche,
    renovar el seguro del coche, Dentist» — the same row twice, in a menu of three)."""
    labels = [str(i.get("label") or "") for i in rows]
    dup = {x for x in labels if labels.count(x) > 1}
    out: list[str] = []
    for i, label in zip(rows, labels):
        hint = str(i.get("hint") or "").strip()
        # The hint goes ONLY on the rows that actually collide: pinning it to every candidate turns a clean
        # three-name menu into three sentences, and it is doing no work on the names that are already unique.
        if label in dup and hint:
            label = f"{label} ({hint})"
        if label not in out:                # rows identical DOWN TO THE HINT are one question, not two
            out.append(label)
    return out


_SHOWN = 6
#: `needs` when no row IS what was named and the rows given back only look like it (INI-083 #565 X1).
NOT_A_ROW = "not_a_row"
#: Why no row was named, as the calling model reads it: homonyms `which_one` (every row IS it; also `ambiguous`/`ref`),
#: look-alikes `not_a_row` (none is), nothing alike `no_match`.
#: An id key given what is no id (§18, §22): a number or «#n» `untyped` (the place the card prints goes in `pos`),
#: an id whose prefix another owner registered `wrong_kind`.
UNTYPED, WRONG_KIND = "untyped", "wrong_kind"
REASON = {"no_match": "no_match", NOT_A_ROW: "not_a_row", UNTYPED: UNTYPED, WRONG_KIND: WRONG_KIND}


def _asks(needs: str, rows: list[dict], total: int, payload: dict | None = None) -> "RefResult":
    """No identity: the rows go back to the CALLER as data — the model that called reads them, calls again with the
    `item` of the one he means and the `payload` given back (a day the reference named is already in it), or asks
    him only if the rows leave it in doubt (INI-083 H5)."""
    shown = rows[:_SHOWN]
    data = [{"item": str(i["id"]), "label": str(i.get("label") or ""), "hint": str(i.get("hint") or "")} for i in shown]
    return RefResult(False, payload, needs=needs, candidates=_qualified(shown), rows=data,
                     more=max(0, total - len(shown)))


def _names(row: dict) -> set[str]:
    """Every name a row DECLARES for itself, normalised: its label and its `also` (a list of other names)."""
    also = row.get("also") or []
    return {_norm(n) for n in [row.get("label"), *([also] if isinstance(also, str) else also)] if _norm(n)}


def identify(ref: str, idx: list[dict], counted: bool = False) -> list[dict]:
    """The rows `ref` names by IDENTITY, never by likeness (INI-083 H5): its id; the number the screen prints
    beside it (`no`, or its place when the list is `counted` and publishes no numbers); or a declared name equal to
    it. Several rows means homonyms; none means `ref` is not a row."""
    given = str(ref or "").strip()
    if not given:
        return []
    hit = [i for i in idx if str(i["id"]) == given]
    if hit:
        return hit[:1]
    num = given.lstrip("#").strip()
    if num.isdigit():
        numbered = [i for i in idx if isinstance(i.get("no"), int)]
        if numbered:
            return [i for i in numbered if i["no"] == int(num)]
        return [idx[int(num) - 1]] if counted and 1 <= int(num) <= len(idx) else []
    q = _norm(given)
    return [i for i in idx if q in _names(i)]


def _near(ref: str, idx: list[dict]) -> list[dict]:
    """The rows that look like `ref`, best first — only to ORDER what the caller reads, never to choose."""
    q = _norm(ref)
    return [i for _, i in _ranked(q, idx) if _coverage(q, _norm(_all_names(i))) > 0]   # shares a word, at least


def _rows_already_named(widget_id, action, ref, given, idx, payload, field) -> "RefResult | None":
    """The reference needs no search: the model ALREADY gave an id that really exists (respected, never overwritten).
    What is no id is refused by what it is (§22): a number, «#n» or «4,5,6» `untyped` (places go in `pos`), an id
    of another owner's kind `wrong_kind` — the prefix alone never accepts: a stored id of any form is a row or not."""
    if given and any(i["id"] == given for i in idx):
        return RefResult(True, payload)
    return None if not given or str(ref or "").strip() else _not_an_id(widget_id, field, given, idx, payload)


def _not_an_id(widget_id, field, given, idx, payload) -> "RefResult | None":
    """An id key's value that is no id, refused by what it is — on EVERY id key of a call, the first and a second
    (§22): a number, «#n» or «4,5,6» `untyped`; an id of another owner's registered kind `wrong_kind`; else None."""
    if all(p.strip().lstrip("#").strip().isdigit() for p in given.split(",")):
        return _asks(UNTYPED, idx, len(idx), payload)
    kind = _ids.kind_of(given)
    if kind and kind != _own_prefix(widget_id, field) and kind in _ids.registered():
        got = _asks(WRONG_KIND, idx, len(idx), payload)
        got.kind = _ids.registered()[kind]
        return got
    return None


def _own_prefix(widget_id: str, field: str) -> str:
    """The prefix the collection whose id is `field` registered in its manifest ("" when it registered none)."""
    cols = (runtime.get(widget_id) or {}).get("collections") or {}
    return next((str(c.get("prefix") or "") for c in cols.values() if isinstance(c, dict) and c.get("id") == field), "")


def _at_places(widget_id: str, action: str, pos, payload: dict, index) -> "RefResult":
    """`pos`: the place(s) the card prints beside its rows (§22), for the action's PRIMARY id key only — read against
    the number each row publishes as printed now (`no` in `ref_index`, never its place in the list nor its id); a list
    that changed since he looked is that gap. Rows that publish no number, or an action that does not count its rows
    (`positional`), make a place `untyped`; several places go to the plural key the action declares (`<field>s`,
    youtube `remove {videoIds}`) or are `untyped`. The id and label it resolved to ride back in `_ref`, for the receipt."""
    field = id_field_for_action(widget_id, action) or ""
    idx = [i for i in index if i.get("field") == field]
    places = pos if isinstance(pos, list) else [pos]
    spec = ((runtime.get(widget_id) or {}).get("actions") or {}).get(action) or {}
    plural = len(places) > 1 and field + "s" in (spec.get("payload") or {})
    if not field or not positional(widget_id, action) or (len(places) > 1 and not plural) or not any(
            isinstance(i.get("no"), int) for i in idx) or not all(str(p).strip().isdigit() for p in places):
        return _asks(UNTYPED, idx, len(idx), payload)
    rows = [[i for i in idx if i.get("no") == int(str(p).strip())] for p in places]
    if not all(len(r) == 1 for r in rows):
        return _asks(NOT_A_ROW, idx, len(idx), payload)
    # A position is an alternative to an identity. Never silently replace a supplied target.
    for key in (field, field + "s"):
        if payload.get(key) not in (None, "", []):
            return _asks(NOT_A_ROW, idx, len(idx), payload)
        payload.pop(key, None)
    payload.update({field + "s": [r[0]["id"] for r in rows]} if plural else {field: rows[0][0]["id"]})
    payload["_ref"] = [{"id": r[0]["id"], "label": r[0]["label"]} for r in rows]
    return RefResult(True, payload)


def resolve(widget_id: str, action: str, ref: str, payload: dict | None = None,
            order: str = "", *, index=None) -> RefResult:
    """The row `action` acts on, by IDENTITY only (INI-083 H5). Returns a `RefResult`:
    - ok=True + payload (the row's id in the declared key) when the reference IS a row (`identify`), when the action
      acts on no existing row, when the key is the widget's own to read (it publishes no rows for it), when the key is
      declared `open` (a row of it OR words it resolves itself: his words go through), or when it is `optional` and
      nothing was named.
    - ok=False otherwise, with `needs` and `rows` as data and `candidates` as labels: 'ambiguous' when every row IS what
      was named (homonyms, their hints tell them apart), 'not_a_row' when none is and these only look like it (share a
      word), 'ref' when nothing was named, 'no_match' when nothing looks like it. The CALLER (the model) chooses by the
      row's `item`, or says it is not there. Never a guess from words. NEVER raises.

    `order` is his sentence: it only fills a key the widget reads itself (no published rows). A key with rows needs
    a row named — the model, whose turn is paid, turns «the dentist one on Thursday» into that row's id.
    """
    payload = ref_day.carried(widget_id, action, ref, dict(payload or {}))   # «X on 2026-10-20» keeps its day
    field = id_field_for_action(widget_id, action)
    if not field:
        return RefResult(True, payload)                       # nothing to resolve (e.g. add_meeting)
    if not _exposes_ref_index(widget_id):                     # the widget resolves its own items (a passage…)
        return _his_words_go_through(payload, field, ref, order)
    idx = [i for i in (index if index is not None else _ref_index(widget_id)) if i.get("field") == field]
    if through := _unpublished_goes_through(ref, payload, field, idx):
        return through
    given = str(payload.get(field) or "").strip()
    if (named_rows := _rows_already_named(widget_id, action, ref, given, idx, payload, field)) is not None:
        return named_rows
    declared = ref_spec(widget_id, action)
    named = str(ref or "").strip() or given
    if not named:
        return RefResult(True, payload) if declared["optional"] else _asks("ref", idx, len(idx), payload)
    hit = identify(named, idx, positional(widget_id, action))
    if len(hit) == 1 or (hit and _one_name_lens(widget_id, action, hit)):
        payload[field] = hit[0]["id"]
        return RefResult(True, payload)
    if hit:                                                   # homonyms: their hints tell them apart, to the caller
        return _asks("ambiguous", hit, len(hit), payload)
    if declared["open"]:                                      # not a row: words the widget resolves itself
        payload[field] = named
        return RefResult(True, payload)
    near = _near(named, idx)
    return _asks(NOT_A_ROW, near, len(near), payload) if near else RefResult(False, payload, needs="no_match")


def resolve_ids(widget_id: str, action: str, payload: dict | None = None, pos=None) -> RefResult:
    """Every id key of a call to its row (`widget_action`'s one door): the first by `resolve`, and a second key
    (`link_contact` `parentId`) by `match` against the rows published for it (a row names its other keys in `keys`).
    A key with no rows, or EMPTY, goes as given (an empty `item` beside `items` is the handler's to read). `pos`, the
    number the card prints beside the row (§22), names it in place of its id."""
    # Resolve all keys from one reading of the target card, including its printed positions.
    card = widget_id
    widget_id, _, sheet = card.partition("::")
    first = id_field_for_action(widget_id, action)
    payload = dict(payload or {})
    if first and sheet and any(payload.get(k) and payload[k] != sheet for k in ("sheet", "q")):
        return _asks(NOT_A_ROW, [], 0, payload)
    idx = _ref_index(card) if first and _exposes_ref_index(widget_id) else []
    if pos not in (None, "", []):
        if not (got := _at_places(widget_id, action, pos, payload, idx)).ok:
            return got
    got = resolve(widget_id, action, "", payload, index=idx) if not first or str(payload.get(first) or "").strip() else RefResult(True, payload)
    if not got.ok:
        return got
    for k, v in list((got.payload or {}).items()) if idx else []:
        rows = [i for i in idx if k in (i["field"], *(i.get("keys") or ()))]
        if k == first or not rows or not str(v or "").strip() or any(str(i["id"]) == str(v) for i in rows):
            continue
        if bad := _not_an_id(widget_id, k, str(v).strip(), rows, got.payload):
            return bad
        if not (m := match(str(v), rows)).ok:
            return m
        got.payload[k] = m.payload["id"]
    return got


def _ranked(query: str, idx: list[dict]) -> list[tuple[float, dict]]:
    """Every row scored against the reference, best first — it ORDERS what a caller reads, it never chooses."""
    return sorted(((_score(query, _norm(_all_names(i))), i) for i in idx), key=lambda s: -s[0])


def _all_names(row: dict) -> str:
    also = row.get("also") or []
    return " ".join([str(row["label"]), *([also] if isinstance(also, str) else [str(a) for a in also])])


def match(ref: str, idx: list[dict]) -> RefResult:
    """The row a reference names in an index that is NOT a card's (the scheduler's jobs), by the same identity as
    `resolve`: its id, its printed number, or a declared name equal to it. `ok` → `payload["id"]`; otherwise `needs`
    with the rows that look like it, for the caller to choose from. Never guesses, never raises."""
    try:
        rows = [i for i in (idx or []) if isinstance(i, dict) and i.get("id") and i.get("label")]
        if not str(ref or "").strip():
            return _asks("ref", rows, len(rows))
        hit = identify(ref, rows)
        if len(hit) == 1:
            return RefResult(True, {"id": hit[0]["id"]})
        if hit:
            return _asks("ambiguous", hit, len(hit))
        near = _near(ref, rows)
        return _asks(NOT_A_ROW, near, len(near)) if near else RefResult(False, needs="no_match")
    except Exception:  # noqa: BLE001 — an unreadable index names nothing: ask, never act
        return RefResult(False, needs="no_match")


def _one_name_lens(widget_id: str, action: str, rows: list[dict]) -> bool:
    """Tied rows that all carry ONE name, under a LENS: any of them is the right one to look at.

    Demo pass 135 (2026-10-15), R2: «when does anna's vacation start? show me in the calendar» — the model answered
    «December 20» and called `open_meeting`, and the reply was replaced by «Which one exactly? I have Anna vacation
    (appointment 2026-12-20), Anna vacation (appointment 2026-12-20 00:00 · every day until …)»: two copies of one
    event in his calendar. A view moves nothing and the operator sees which row it opened; the question stays for
    every act that writes, and for rows with different names."""
    if len({_norm(str(i.get("label") or "")) for i in rows}) != 1:
        return False
    try:
        from widgets import actions as _wactions, runtime
        spec = ((runtime.get(str(widget_id).split("::", 1)[0]) or {}).get("actions") or {}).get(action)
        return _wactions.is_view(spec, action)
    except Exception:  # noqa: BLE001
        return False


def label_for(widget_id: str, field: str, item_id: str) -> str:
    """HUMAN label for widget item `item_id` (`field`) — to compose a readable message (e.g. confirmation text)
    without exposing the internal id. '' if not found. Generic (reads `ref_index`)."""
    iid = str(item_id or "").strip()
    if not iid:
        return ""
    for i in _ref_index(widget_id):
        if i.get("field") == field and str(i.get("id")) == iid:
            return str(i.get("label") or "").strip()
    return ""


_MAX_DIGEST_CHARS = 1800


def prompt_digest(widget_id: str) -> str:
    """REAL content of an OPEN widget, so the brain can REASON about what the operator has in front of them — not just
    name it. OPTIONAL contract in the widget's `data.py`:

        def prompt_digest() -> str:
            '''Text summary of what is inside NOW. Compact: travels in every turn prompt.'''

    Why it exists (2026-08-09): `items_line` only publishes `label (hint)`, so when asked "does the hotel in proposal
    2 have wifi?" —a fact WRITTEN in the card the operator is looking at— the brain did not have it in the prompt:
    it either guessed or escalated a new search to recover something it already had. That is the difference between a
    screen the agent SEES and one it has merely rendered.

    Intentionally bounded (`_MAX_DIGEST_CHARS`): this is a summary for reasoning, not the full record — complete
    detail lives in the widget itself (its detail view), not in every turn prompt. Only requested for OPEN widgets, so
    a large catalog pays nothing for this.
    Best-effort: a broken widget cannot break the turn."""
    from widgets import hooks
    # An INSTANCE (`results::4e8213-ls1`) is its base's module and that sheet (demo pass 2026-09-28, S3: the
    # read of the monitors sheet came back EMPTY because `widgets.results::4e8213-ls1.data` does not exist,
    # and the repair pass, with nothing in front of it, answered with a title from another errand).
    base, _, inst = str(widget_id or "").partition("::")
    got = hooks.call(base, "prompt_digest", *([inst] if inst else []), wait=hooks.READ_S)   # a digest that takes no sheet gets none
    if got is hooks.NONE:
        return ""
    out = str(got or "").strip()
    if len(out) > _MAX_DIGEST_CHARS:
        out = out[:_MAX_DIGEST_CHARS].rsplit("\n", 1)[0] + "\n… (recortado — el resto está en el propio widget)"
    return out


_asking = threading.local()


def _shows_something(widget_id: str) -> bool:
    """No ROWS is not «nothing on the card» (V2-812). The music card with a song on it and no saved lists was
    reported «ABIERTA pero VACÍA» every turn, and asked «are you sure it isn't muted?» the brain answered that the
    card was empty. Emptiness is the widget's to say: a card whose published interior (`prompt_digest`) says
    something is showing that. Guarded against a digest that itself asks for the items line."""
    busy = getattr(_asking, "ids", None)
    if busy is None:
        busy = _asking.ids = set()
    if widget_id in busy:
        return False
    busy.add(widget_id)
    try:
        return bool(prompt_digest(widget_id))
    finally:
        busy.discard(widget_id)


def items_line(widget_id: str) -> str:
    """Compact line with the widget's LIVE items (label + hint) for the brain brief, so it knows WHAT exists and can
    reference it naturally. No internal ids (the model references by language).

    EMPTY ≠ NO INDEX (fix 2026-08-02): a widget that exposes `ref_index` but has nothing inside SAYS so. Previously it
    returned "" in both cases, so the brain could not distinguish "this card is open and empty" from "this card does
    not publish its items" — and with the results sheet open and blank it answered "here it is" to the operator, who
    saw nothing. An empty widget is a fact the brain must see."""
    if not _exposes_ref_index(widget_id):
        return ""
    idx = _ref_index(widget_id)
    if not idx and _shows_something(widget_id):
        return ""
    if not idx:
        return ("items ahora: NINGUNO — el widget está ABIERTO pero VACÍO: el operador no ve NADA dentro, así que "
                "no des por entregado lo que hay que poner ahí")
    bits = []
    for i in idx[:12]:
        h = str(i.get("hint") or "").strip()
        bits.append(f"«{i['label']}»" + (f" ({h})" if h else ""))
    return "items ahora: " + " · ".join(bits)
