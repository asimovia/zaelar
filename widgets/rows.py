"""widgets/rows.py — the GENERIC data door: any operation over a widget's rows, through the same funnel.

## Why this exists (operator, 2026-09-16)

A worker may do anything with a card's data — but never by writing `widgets/_data/<id>/state.json` itself:
  1. **Mirror.** The agenda IS the calendar (V2-643): a row deleted in the file stays in Google and comes back.
  2. **Screen.** `store.save` is what notifies the canvas; a file written from outside shows yesterday.
  3. **One writer.** The store's lock and its snapshot (`store.history`) only exist inside `save`.
  4. **The contract.** V2-705 lives in `server_api._dispatch`; going around it is going back to the 147 DELETEs.

So the freedom is real and it enters by the front door. **This module is a RESOLVER, not a second writer.**
It turns an expression over the data — «the meetings whose title contains crypto», «everything before
today» — into the rows it matches, and then runs the widget's OWN declared action once per row, selector
filled. The mirror, the canvas notification, the snapshot and the contract all come along for free because
nothing new writes anything. A collection with no declared action for that operation (a generated widget
with a plain list) falls back to writing the store through `save`, which is still the single writer.

That is the `party.py` shape applied to data: the model may express ANY operation it can reason about, and
the ENGINE decides what may happen. Freedom of reasoning, zero freedom of consequence.

## The gate is the RADIUS, not the verb

`cancel_meeting` was FAST and `clear_all` was CONFIRM, while a `cancel_meeting` with an empty payload WAS
`clear_all` — the friction sat on the NAME of the action instead of on how much it touches. Here it sits
where it belongs:

  · **nothing matched** → refused, with what the collection does hold. An expression that matches no row is
    a misunderstanding, and «no rows» must never quietly mean «no change» on a delete the operator is
    waiting to hear about.
  · **one row** → runs. `store.save` snapshots what it overwrites.
  · **more than one** → CONFIRM, and the question carries the COUNT and the first names, because «are you
    sure?» over an unnamed number is not a question anybody can answer.

## What `where` may say

Closed in OPERATORS, open in CONTENT — the same split as the harness's verifiers. A key may carry a
suffix: `title~` contains (`name|chatId~` — in any of those fields), `date>=` / `date<=` / `date>` / `date<` compare as strings (ISO dates sort
correctly), `status!` is not-equal, a bare key is equality, and a list value means «any of these». String
comparison folds case and accents for human text. Row identities retain their exact type and spelling.
Nothing here parses natural language: that is the model's half, and it has the schema to do it with.

## Saying «all of these EXCEPT those» (V2-720)

`where` alone can only say «these». The sentence a person actually speaks is «clear today except Ivan's
meeting», and until an exception had its own key it had to be smuggled into `where` as a not-equal — which
reads correctly for one name and INVERTS for a list. So the expression has three clauses: `where` takes,
`not`/`except` (one clause or several) leaves out, and `ids` — the id field as `rows.list` handed it back —
names the exact rows. That last one is the whole «prepare a group and work with it» shape: list what is
really there, pick from THAT, act on precisely those, one row at a time through the widget's own action.
The exception is applied last and wins over `ids`, because the safe reading of a contradiction on a
destructive call is the one that touches less.
"""
from __future__ import annotations

import json
import time
import unicodedata
from collections import Counter
from decimal import Decimal

from i18n import langs, quantities

ID_PREFIXES = {"r_": "legacy: a widget row put with no id"}  # its ids' kinds (runtime_ids)

#: A read never returns an unbounded store (the agenda answered `read_widget` with 59 955 bytes once, and
#: the worker could not read the file it was handed — V2-692c). The model pages with `where`, not with luck.
MAX_ROWS = 60

#: Ops a collection accepts unless its manifest says otherwise.
ALL_OPS = ("list", "put", "patch", "delete")

NOTHING_MATCHED = "nothing_matched"
NEEDS_CONFIRM = "needs_confirm"
UNKNOWN_COLLECTION = "unknown_collection"
OP_NOT_ALLOWED = "op_not_allowed"

_SUFFIXES = ("~", ">=", "<=", "!=", "!", ">", "<")


def _fold(v) -> str:
    n = unicodedata.normalize("NFKD", str(v if v is not None else ""))
    return "".join(c for c in n if not unicodedata.combining(c)).strip().lower()


# ── what a widget DECLARES it holds ─────────────────────────────────────────────────────────────────────

def declared(widget_id: str) -> dict:
    """The collections this widget declares in its manifest, or {} — never guessed from the data.

    Inference was tried and dropped: on this tree `agenda.meetings` rows carry `id` OR `googleId` depending
    on where they came from, `mensajeria.items` key on `messageId`, and half the lists are empty at rest,
    so a reader would have had to guess the id field from whichever row happened to be first. A widget's
    manifest is where its shape is declared — the one place the operator's doctrine puts rails."""
    try:
        from . import runtime
        # A sheet INSTANCE (`results::f92199-ls1`) declares what its card declares: the end state a worker states on
        # its own sheet, `hbwidget rows results list` and `verify` all name the instance, and the manifest is the
        # card's (measured 2026-11-06: every search worker's `report goal` on the results sheet was refused as an
        # undeclared collection — the sheet declared none, and nothing read through the instance id).
        base = str(widget_id or "").split("::", 1)[0].strip().lower()
        cols = (runtime.get(base) or {}).get("collections")
        cols = cols if isinstance(cols, dict) else {}
        from . import acceptance                       # its criteria are a collection it carries, undeclared
        return {**cols, acceptance.COLLECTION: acceptance.SPEC} if acceptance.carried_by(base) else cols
    except Exception:  # noqa: BLE001
        return {}


def spec(widget_id: str, collection: str) -> dict:
    return declared(widget_id).get(str(collection or "").strip()) or {}


def ops_for(widget_id: str, collection: str) -> tuple[str, ...]:
    declared_ops = spec(widget_id, collection).get("ops")
    if isinstance(declared_ops, list) and declared_ops:
        return tuple(str(o) for o in declared_ops)
    return ALL_OPS


def schema(widget_id: str) -> dict:
    """What `hbwidget read` hands the worker: per collection, its id field, what it can be filtered by, and
    which operations it takes. The STRUCTURE he asked the worker to be able to see — from the manifest plus
    the keys the live rows actually carry, so a field that exists is never invisible."""
    out: dict = {}
    for coll, cspec in declared(widget_id).items():
        rows = _rows(widget_id, coll)
        # the fields the manifest DECLARES come first: a sheet still empty when the worker reads it (every search
        # errand starts that way) would otherwise show a collection with no field to write its end state against
        fields: list[str] = [str(f) for f in (cspec.get("fields") or []) if isinstance(f, str)] if isinstance(cspec.get("fields"), list) else []
        for r in rows[:20]:
            for k in r:
                if k not in fields:
                    fields.append(k)
        out[coll] = {"id": cspec.get("id") or "id", "count": len(rows), "fields": fields,
                     "ops": list(ops_for(widget_id, coll)),
                     **({"mirror": cspec.get("mirror")} if cspec.get("mirror") else {})}
    return out


# ── the expression ──────────────────────────────────────────────────────────────────────────────────────

def _split(key: str) -> tuple[str, str]:
    k = str(key or "")
    for suf in _SUFFIXES:
        if k.endswith(suf) and len(k) > len(suf):
            return k[: -len(suf)], ("!=" if suf == "!" else suf)
    return k, "="


def operator(key: str) -> str:
    """The operator a `where` key carries («title~» → «~», «date» → «=»): the grammar read in one place."""
    return _split(key)[1]


def _same_id(value, want) -> bool:
    # Even trimming an opaque selector can make one deletion select two rows.
    return type(value) is type(want) and value is not None and value == want


def _one(value, op: str, want, locale="", identity=False, unknown=False) -> bool:
    if isinstance(want, (list, tuple, set)):
        # A list is «any of these» — except under a NEGATIVE operator, where it is «none of these» (V2-720).
        # `any()` there answered True for every row (every value differs from at least one of three names),
        # so `{"title!": [a, b, c]}` — «delete the day except those three» — selected the whole day, the three
        # keepers included. A group expression that quietly means its own opposite on a delete is the shape
        # that cost Ivan's ten o'clock; the two readings must not share a code path.
        combine = all if op == "!=" else any
        return combine(_one(value, op, w, locale, identity, unknown) for w in want)
    left_unit, right_unit = unit_of(value), unit_of(want)
    # A required unit must be attested. Unknowns cannot select a row, even through != or an exclusion.
    if right_unit and (identity or op == "~" or left_unit != right_unit):
        return unknown
    if op == "~":
        # Explicit text search also applies to a human label used as the collection key.
        return bool(term := _fold(want)) and term in _fold(value)
    if op in ("=", "!="):
        if identity:
            same = _same_id(value, want)
        elif isinstance(value, bool) or isinstance(want, bool):
            same = not left_unit and _fold(value) == _fold(want)
        elif left_unit or right_unit:
            left, right = quantity(value, locale), quantity(want)
            if left is None or right is None:
                return unknown
            same = left == right
        else:
            # Preserve literal equality for untyped fields without treating ambiguous amounts as different.
            a, b = _fold(value), _fold(want)
            if (a or b) and _numeric_text(a) and _numeric_text(b):
                left, right = quantity(value, locale), quantity(want)
                if left is None or right is None or (left == right) != (a == b):
                    return unknown
            same = a == b
        return same if op == "=" else not same
    # Opaque keys declare no order. Even digit strings can reverse order under lexical comparison.
    if identity or isinstance(value, bool) or isinstance(want, bool):
        return unknown
    a, b = quantity(value, locale), quantity(want)
    if a is None or b is None:
        if a is not None or b is not None or isinstance(value, dict) or isinstance(want, dict):
            return unknown
        a, b = _fold(value), _fold(want)
        if not a or not b or _numeric_text(a) or _numeric_text(b):
            return unknown
    if op == ">=":
        return a >= b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    return a < b


def _numeric_text(text: str) -> bool:
    return all(c.isdigit() or c in "+−-., " + quantities.SPACES for c in text) and text.count("-") <= 1


def unit_of(record) -> str:
    """A unit declares the value field canonical even if the source displays a different separator."""
    unit = record.get("unit") if isinstance(record, dict) and "value" in record else None
    return unit.strip() if isinstance(unit, str) else ""


def quantity(value, locale="") -> Decimal | None:
    """JSON numbers already have a scale. For text require a source or agreement across valid readings."""
    if unit_of(value):
        value = value["value"]
        if isinstance(value, str):
            try:
                number = Decimal(quantities.canonical(value))
            except ValueError:
                number = None  # Invalid canonical data cannot be rescued by a locale.
            return number
    if type(value) in (int, float, Decimal):
        number = Decimal(str(value))
        return number if number.is_finite() else None
    if not isinstance(value, str) or not isinstance(locale, str):
        return None
    readings = set()
    for code in ([locale] if locale else langs.LANGUAGES):
        try:
            number = quantities.parse(value, code)
        except ValueError:
            number = None  # This convention cannot read the whole field.
        if number is not None:
            readings.add(number)
    return readings.pop() if len(readings) == 1 else None


def matches(row: dict, where: dict | None, id_field="id", *, unknown=False) -> bool:
    """Does this row satisfy every clause? An empty `where` matches everything — deliberately, because the
    callers that can act on «everything» are gated by RADIUS below, not by pretending they cannot say it."""
    if not isinstance(where, dict) or not where:
        return True
    for key, want in where.items():
        field, op = _split(key)
        # `name|chatId~` — any of these FIELDS (demo pass 137, E3: the mail went to «quinn@example.com», the sent row
        # names «Quinn» and keeps the address in `chatId`, and a send that left was judged unmet and reported as
        # failed). Under a negative operator every field must differ, as with a list of values.
        typed = id_field != "value" and op != "~" and unit_of(row)
        hits = [_one(row if typed and f == "value" else row.get(f), op, want,
                     row.get("source_locale", ""), f in ("id", id_field), unknown)
                for f in field.split("|") if f]
        if not (all(hits) if op == "!=" else any(hits)):
            return False
    return True


def _identified(row: dict, field: str) -> dict:
    """Expose the stored id under the collection selector without changing the source or masking a native field."""
    return {**row, field: row["id"]} if field not in row and row.get("id") is not None else row


def _rows(widget_id: str, collection: str) -> list[dict]:
    return held(widget_id, collection) or []


def held(widget_id: str, collection: str) -> list[dict] | None:
    """The collection's rows, or None when they could not be READ — no store, a file that does not parse, no such
    list. A reader that acts on absence (a sync that invalidates what is gone) must tell «empty» from «unread»: a
    truly emptied collection is an empty list in a store that was read."""
    try:
        coll = str(collection or "").strip()
        cspec = spec(widget_id, coll)
        from . import acceptance
        if coll == acceptance.COLLECTION and cspec is acceptance.SPEC:
            return acceptance.rows(widget_id)          # read from the widget's folder: it travels with the code
        if str(cspec.get("from") or "") == "view":
            # V2-776 L2 — a collection the widget DERIVES (what it sent, its headings, a series' occurrences)
            # is read from its view, never from the store: the store holds rows, the view holds facts.
            from nucleo import truth as _truth
            view = _truth.widget_view(widget_id) or {}
            rows = view.get(str(cspec.get("key") or coll))
        else:
            from . import store
            # a collection may read another list of its store by name (`key`): two readings of one list; a dotted
            # key reads a list held deeper in the store (`browse.search.candidates`)
            rows = store.load(widget_id, {})                                     # unparsable → {}: no list
            for part in str(cspec.get("key") or coll).split("."):
                rows = rows.get(part) if isinstance(rows, dict) else None
        field = cspec.get("id") or "id"
        return [_identified(r, field) for r in rows if isinstance(r, dict)] if isinstance(rows, list) else None
    except Exception:  # noqa: BLE001
        return None


def _held(where, rows: list[dict], idf: str):
    """`where` (or a list of them) with each identity selector said as the rows hold it: a whole number said as its
    own digits («1», as a model writes it) is the row 1 unless a row holds the text «1»; «01», « 1», «1.0» and
    booleans stay what they are (V2-980-T8)."""
    if isinstance(where, (list, tuple)):
        return [_held(w, rows, idf) for w in where]
    keys = {v for r in rows for f in ("id", idf) if isinstance(v := r.get(f), (str, int))}

    def said(v):
        if isinstance(v, list):
            return [said(x) for x in v]
        return next((k for k in keys if type(k) is int and str(k) == v), v) if type(v) is str and v not in keys else v
    return {k: said(v) if _split(k)[0] in ("id", idf) and _split(k)[1] in ("=", "!=") else v
            for k, v in where.items()} if isinstance(where, dict) else where


def excluded(row: dict, nots, id_field="id") -> bool:
    """Does this row match ANY of the exclusion clauses? Each clause is a `where` of its own, so «everything
    today except the meeting with Ivan and the dentist» is two clauses, not one impossible one."""
    for clause in (nots if isinstance(nots, (list, tuple)) else [nots]):
        if isinstance(clause, dict) and clause and matches(row, clause, id_field, unknown=True):
            return True
    return False


def group(widget_id: str, collection: str, payload: dict | None, held_rows: list[dict] | None = None) -> list[dict]:
    """The rows an expression names — THE GROUP (V2-720).

    Three clauses, and a person's sentence usually needs two of them at once:

      · `where`  — what to take («date: today»). Empty takes the collection.
      · `not` / `except` — what to leave out of it, as one clause or several. This is the half that was
        missing: `where` alone can only say «these», and «all of today EXCEPT Ivan's» is the shape the
        operator actually speaks. Expressing it through `title!` worked for one name and inverted itself
        for a list, so the exception now has its own key and reads the same for one name or five.
      · `ids` — the exact rows, by the collection's declared id field, as `rows.list` handed them back.
        This is «prepare a group and then work with it»: list, pick, act on precisely those, one by one.

    `ids` narrows what `where` took; the exclusions are applied last, so an id that is also excluded stays
    out — the exception always wins, because on a destructive call the safe reading of a contradiction is
    the one that touches less. Supplied rows have already been projected by the collection reader."""
    pl = payload if isinstance(payload, dict) else {}
    coll = str(pl.get("collection") or pl.get("coll") or "").strip()
    where = pl.get("where") if isinstance(pl.get("where"), dict) else {}
    nots = pl.get("not") if pl.get("not") is not None else (
        pl.get("except") if pl.get("except") is not None else pl.get("without"))
    ids = pl.get("ids") if isinstance(pl.get("ids"), (list, tuple)) else None
    idf = str(spec(widget_id, coll).get("id") or "id")

    source = _rows(widget_id, coll) if held_rows is None else held_rows
    where, nots = _held(where, source, idf), _held(nots, source, idf)
    out = [r for r in source if matches(r, where, idf)]
    if ids is not None:
        ids = _held({"id": list(ids)}, source, "id")["id"]
        out = [r for r in out if _one(r.get(idf, r.get("id")), "=", ids, identity=True)]
    if nots:
        out = [r for r in out if not excluded(r, nots, idf)]
    return out


def select(widget_id: str, collection: str, where: dict | None) -> list[dict]:
    cspec = spec(widget_id, collection)
    where, held = relabel(where, cspec), _rows(widget_id, collection)
    where = _held(where, held, str(cspec.get("id") or "id"))
    return [r for r in held if matches(r, where, cspec.get("id"))]


def relabel(where, cspec: dict):
    """`title` is the grammar's word for a row's NAME; a collection that declares its own `label` (contactos: `name`)
    is read there too. Demo pass 144 (2026-10-19): the inferred end state of «save Quinn and Rowan in my contacts» said
    `contacts[title~=Quinn]` and a contact on file would have read as missing — every row stores `name`."""
    lab = str((cspec or {}).get("label") or "")
    if not (lab and lab != "title" and isinstance(where, dict)):
        return where
    out = {}
    for key, want in where.items():
        field, op = _split(key)
        suffix = str(key)[len(field):]
        out["|".join(f"title|{lab}" if f == "title" else f for f in field.split("|")) + suffix] = want   # both: never less
    return out


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _label(cspec: dict, row: dict) -> str:
    key = str(cspec.get("label") or "title")
    return str(row.get(key) or row.get("title") or row.get("name") or row.get("id") or "?")[:60]


# ── the door ────────────────────────────────────────────────────────────────────────────────────────────

def _refuse(error: str, detail: str, **extra) -> dict:
    return {"ok": False, "error": error, "detail": detail, **extra}


def plan(widget_id: str, op: str, payload: dict | None) -> dict:
    """What this expression WOULD do, decided before anything happens: the rows it matches, whether it needs
    the operator's OK, and which declared action carries each row. Pure — it writes nothing, which is what
    lets the confirm gate ask an honest question and the tests check the gate without a store."""
    wid = str(widget_id or "").strip().lower()
    op = str(op or "").strip()
    pl = payload if isinstance(payload, dict) else {}
    coll = str(pl.get("collection") or pl.get("coll") or "").strip()

    cols = declared(wid)
    if not cols:
        return _refuse(UNKNOWN_COLLECTION, f"«{wid}» no declara colecciones de datos.", collections=[])
    if op not in ALL_OPS:            # a collection written where the op goes (`rows.held`): the call it meant, named
        return _refuse(OP_NOT_ALLOWED, f"«rows.{op}» no es una operación (son {', '.join(ALL_OPS)})"
                       + (f": para leer «{op}», rows.list con collection=«{op}»." if op in cols else "."),
                       collections=sorted(cols))
    if coll not in cols:
        return _refuse(UNKNOWN_COLLECTION,
                       f"«{coll or '∅'}» no es una colección de «{wid}». Tiene: {', '.join(sorted(cols))}.",
                       collections=sorted(cols), about=__import__("widgets.rows_range", fromlist=["x"]).abouts(cols))
    if op not in ops_for(wid, coll):
        return _refuse(OP_NOT_ALLOWED,
                       f"«{coll}» no admite «{op}» (admite {', '.join(ops_for(wid, coll))}).")

    cspec = cols[coll]
    if op == "list":                    # one answer shape, ranged or not: what matched, and how complete (rows_range)
        from . import rows_range
        got, read = rows_range.ranged_rows(wid, coll, cspec, pl.get("where"), _today())
        if got is None and cspec.get("range"):        # a span that could not be read is never an empty one
            return _refuse("unread", f"«{coll}» could not be read now: nothing is known about it, never «none».")
        held_rows = [_identified(r, cspec.get("id") or "id") for r in got] if got is not None else _rows(wid, coll)
        nots = pl.get("not") if pl.get("not") is not None else pl.get("except")
        if (odd := rows_range.unknown_fields(cspec, held_rows, [pl.get("where"), *(nots if isinstance(nots, list) else [nots])])):
            return _refuse("unknown_field", f"«{coll}» has no field {', '.join(odd)}: a clause on it matches nothing, "
                           "never «none».", fields=sorted({k for r in held_rows[:20] for k in r} | set(cspec.get("fields") or [])))
        rows = group(wid, coll, {**pl, "collection": coll}, held_rows)
        return {"ok": True, "op": op, "collection": coll, "confirm": False,
                **rows_range.answer(coll, {"max_rows": MAX_ROWS, **cspec}, rows, pl.get("limit"), read)}
    rows = group(wid, coll, {**pl, "collection": coll})
    if op == "put":
        return {"ok": True, "op": op, "collection": coll, "n": 1, "rows": [], "confirm": False,
                "id_field": str(cspec.get("id") or "id"), "via": (cspec.get("via") or {}).get("put", "")}

    # patch / delete act on what MATCHED, so nothing matching is a misunderstanding, never a silent no-op.
    if not rows:
        have = [_label(cspec, r) for r in _rows(wid, coll)[:8]]
        return _refuse(NOTHING_MATCHED,
                       f"Ninguna fila de «{coll}» cumple eso, así que no he tocado nada."
                       + (f" Hay: {'; '.join(have)}." if have else ""),
                       options=have, collection=coll)

    return {"ok": True, "op": op, "collection": coll, "n": len(rows), "rows": rows,
            # THE RADIUS, and it is the whole gate. One row runs (the store snapshots what it overwrites);
            # more than one asks, and the question carries the count and the names — «are you sure?» over an
            # unnamed number is not a question anybody can answer.
            "confirm": len(rows) > 1,
            "names": [_label(cspec, r) for r in rows[:8]],
            "via": (cspec.get("via") or {}).get(op, ""),
            "id_field": str(cspec.get("id") or "id"),
            "mirror": cspec.get("mirror") or ""}


async def apply(widget_id: str, op: str, payload: dict | None, *, confirmed: bool = False) -> dict:
    """Run the expression. Refusals and the confirm ask come back in the shape every `apply_action` uses."""
    p = plan(widget_id, op, payload)
    if not p.get("ok"):
        return p
    if p.get("confirm") and not confirmed:
        names = "; ".join(p.get("names") or [])
        from i18n import langs as _lg      # his language, never a literal here
        return _refuse(NEEDS_CONFIRM,
                       _lg.current_language().rows_many_confirm.format(
                           n=p["n"], collection=p["collection"], names=f" ({names})" if names else ""),
                       n=p["n"], names=p.get("names") or [], collection=p["collection"],
                       needs_confirm=True)
    if op == "list":
        return {k: v for k, v in p.items() if k not in ("op", "confirm")}

    wid = str(widget_id or "").strip().lower()
    pl = payload if isinstance(payload, dict) else {}
    via = str(p.get("via") or "")
    done, failed = 0, []

    if via:
        # THE DECLARED ACTION CARRIES IT. This is the whole design: the generic door resolves WHICH rows and
        # the widget's own action decides WHAT HAPPENS to each — so the Google delete, the canvas refresh and
        # the V2-705 contract all still run, and there is no second doctrine about the same data.
        from .server_api import dispatch_raw
        id_field = p.get("id_field") or "id"
        for row in (p["rows"] if op != "put" else [pl.get("row") or {}]):
            call = dict(pl.get("set") or {}) if op == "patch" else {}
            if op == "put":
                call = dict(row)
            else:
                call[id_field] = next((row[k] for k in (id_field, "id", "title", "name")
                                       if row.get(k) is not None), None)
                if id_field != "title" and row.get("title"):
                    call.setdefault("title", row["title"])
            res = await dispatch_raw(wid, via, call)
            if isinstance(res, dict) and res.get("ok") is False:
                failed.append(str(res.get("error") or res.get("message") or "?"))
            else:
                done += 1
    else:
        # No declared action for this collection: write the store, which is still the SINGLE writer and still
        # snapshots. This is the path a generated widget with a plain list takes.
        from . import store
        db = store.load(wid, {})
        rows = [r for r in (db.get(p["collection"]) or []) if isinstance(r, dict)]
        # THE ROWS THE PLAN RESOLVED, never the expression re-read here (V2-720): re-filtering on `where`
        # alone dropped the exclusions and the id list, so the confirm question described one group and this
        # branch deleted a larger one.
        id_field = p.get("id_field") or "id"
        # Python equates False with 0 even inside dictionaries. Match each planned JSON row once.
        planned = Counter(json.dumps(r, sort_keys=True) for r in p["rows"])

        def selected(row):
            key = json.dumps(_identified(row, id_field), sort_keys=True)
            if not planned[key]:
                return False
            planned[key] -= 1
            return True

        if op == "delete":
            keep = [r for r in rows if not selected(r)]
            done = len(rows) - len(keep)
            db[p["collection"]] = keep
        elif op == "patch":
            sets = pl.get("set") if isinstance(pl.get("set"), dict) else {}
            for r in rows:
                if selected(r):
                    r.update(sets)
                    done += 1
            db[p["collection"]] = rows
        else:                                   # put
            row = dict(pl.get("row") or {})
            row = _identified(row, id_field)
            row.setdefault(id_field, f"r_{int(time.time() * 1000)}")
            rows = [r for r in rows if not _same_id(r.get(id_field, r.get("id")), row[id_field])] + [row]
            db[p["collection"]] = rows
            done = 1
        store.save(wid, db)

    try:
        from voice.observer import emit as _emit
        _emit("widget", f"🧮 rows.{op} · {done} fila(s)", text="; ".join(p.get("names") or [])[:160],
              extra={"id": wid, "action": f"rows.{op}", "collection": p["collection"],
                     "n": p["n"], "done": done, "via": via, "failed": failed[:3]})
    except Exception:  # noqa: BLE001
        pass

    out = {"ok": not failed or done > 0, "op": op, "collection": p["collection"],
           "n": p["n"], "done": done}
    if failed:
        out["failed"] = failed[:5]
    return out


# ── the pick: one row of a list, chosen against the request's condition (INI-090 S5) ─────────────────────────────

#: The manifest key of an action that PICKS one row of a declared collection: {"collection": …, "acted": …}. `acted` is
#: the field the card reports for the row it acts on (`report.playing_id`), read by the verdict; optional.
PICKS = "picks"


def picks(widget_id: str, action: str) -> dict:
    """What this action declares it picks from, or {}."""
    from . import runtime
    acts = (runtime.get(str(widget_id or "").split("::", 1)[0].strip().lower()) or {}).get("actions")
    got = (acts.get(str(action or "")) if isinstance(acts, dict) else None) or {}
    got = got.get(PICKS) if isinstance(got, dict) else None
    return got if isinstance(got, dict) and got.get("collection") else {}


def _said(cspec: dict, row: dict, where: dict) -> str:
    """A row as a refusal names it: its label and the values of the fields the condition asked about."""
    fields = [_split(k)[0] for k in where]
    vals = [f"{f}={row.get(f)}" for x in fields for f in x.split("|") if row.get(f) not in (None, "")]
    return _label(cspec, row) + (f" ({', '.join(dict.fromkeys(vals))})" if vals else "")


def pick(widget_id: str, collection: str, where: dict | None, item=None, rows: list | None = None) -> dict:
    """The row a pick acts on, decided BEFORE it acts: {ok, index (0-based), row} — or `nothing_matched`, with what the
    collection holds, when no row meets `where` or the row `item` names does not. No `where`: the item as named, or
    the first row. `rows` are the ones the caller already holds (an act that has just fetched them); else the store's.

    The condition is the model's half (the request, written in this grammar); the rows' fields are the owner's
    (declared in its manifest); this only compares the two. Pure: it writes nothing."""
    cspec = spec(widget_id, collection)
    rows = [_identified(r, cspec.get("id") or "id") for r in rows] if rows is not None else _rows(widget_id, collection)
    where = relabel(where if isinstance(where, dict) else {}, cspec)
    ok = [i for i, r in enumerate(rows) if matches(r, where, cspec.get("id"))]
    ref = str(item if item is not None else "").strip()
    if ref:
        from . import result_refs
        lab, cid = str(cspec.get("label") or "title"), str(cspec.get("id") or "")
        i = next((k for k, r in enumerate(rows) if cid and str(r.get(cid) or "") == ref), None)   # its id first
        if i is None:
            i = result_refs.resolve([{"title": r.get(lab) or r.get("title") or ""} for r in rows], ref)
        if i is None:
            return _refuse("item_not_found", f"«{ref}» does not name a row of «{collection}».", item=ref,
                           count=len(rows), collection=collection)
        ok = [i] if i in ok else []
    if not ok:
        return _refuse(NOTHING_MATCHED, f"No row of «{collection}» meets the condition: nothing was acted on.",
                       where=where, collection=collection, nothing_done=True,
                       options=[_said(cspec, r, where) for r in rows[:8]])
    return {"ok": True, "index": ok[0], "row": rows[ok[0]]}
