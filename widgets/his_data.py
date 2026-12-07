"""widgets/his_data.py — is HIS data copied into a draft? The comparison the install door runs (`install.install`,
INI-083 N1/N13): his records read through the rows door, every value in the forms it compares by, and one pass over
the draft's text in those same forms.

A value of his compares by its text form (`fold`: marks, case, spacing and edge punctuation folded) and, for a field
its owner keys (`identifying` in the holder's manifest), by the owner's key, which is also asked about every run of
the draft's words. A key that fails on a STORED value fails closed: that value counts alone, by its text form. A
pass that cannot finish inside its budget says so, and the door refuses: what it did not compare is never taken as
clean.

A field its owner declares as carrying another field of the row (`parts`: an address carries its row's city) adds
its rest as a value of its own (the place): alone it names nobody, with the city — or any other field of the row — it
is his record by the two-field rule (`_record`), so «plaza Mayor de Cercedilla» is his «Plaza Mayor, Cercedilla»; the
whole stored spelling still identifies alone (INI-083 N13).

The door judges what a draft WROTE (INI-083 K1-K2): a draft of an installed widget inherits its files, and a line
the same file of its base already carried — read where the widget is installed, at the revision the draft's `.base`
names — is not this build's copy; a base that moved since is no base (every line is judged). Inherited text pairs with
a written value into his record, never refuses alone.

What it does not cover: a place alone («plaza de olavide» with no city); an abbreviation of it («Pl. Mayor»); an
address that names its city twice («Calle Madrid 5, Madrid»: the FIRST one is taken out, so the place kept is
«calle 5 madrid»); an address that carries more than its city («Plaza Mayor, Cercedilla (Madrid)»: the place kept
is «plaza mayor madrid», which «plaza Mayor de Cercedilla» does not carry); a
lone value of a field that does not identify on its own (a full name with no other datum of that person — the check's sentinel rows catch a widget that shows a copy); values of ONE field that each name nobody
alone (two short service numbers, two aliases, a list of cities), which name nobody together either (INI-083 A4); and
a keyed value written with more padding than a run is asked about: the owner's key is asked about runs of whole words
up to `n + n//2 + 4` characters, `n` the longest stored value it keys («6 0 0 1 1 2 2 3 3» is longer than that for «600112233»).
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata

from widgets import access

#: What reading his records may take (`his_records`), and the pass over one draft (`copied`): past either, the door
#: refuses. The pass is sized by the largest folder a widget may have (`check/budgets.CODE_BYTES`, 1 MB): measured
#: 2.1-2.6 s against 4,100 rows on a laptop, in lines or as one minified line; three times that for a slower machine.
SCAN_BUDGET_S, PASS_BUDGET_S = 1.0, 8.0


def fold(v) -> str:
    """The door's comparable form of a text: marks stripped, case folded, its runs of letters and digits joined by one
    space — any other character separates them, not only a space («Plaza  de Olavide,Madrid» and «plaza de olavide
    madrid» are one value; INI-083 N13). What a value compares by when its owner declares no key, and how a draft's
    text is read."""
    s = str(v or "")
    if not s.isascii():                      # an ASCII text has no marks to strip
        s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return " ".join("".join(ch if ch.isalnum() else " " for ch in s.lower()).split())   # runs of letters and digits


def _trim(w: str) -> str:
    i, j = 0, len(w)
    while i < j and not w[i].isalnum():
        i += 1
    while j > i and not w[j - 1].isalnum():
        j -= 1
    return w[i:j]


def owner_key(holder: str, name: str):
    """The holder's own key `module.function` (see `identifying`): value -> the form two values of it compare by, ""
    when a value names nobody alone; asked through the one door to a widget's python (`hooks`). None when it declares
    one it does not have: then every value of the field counts, by its text form (the door refuses more, never less).
    The key answers None when it fails on a value (NONE: it raised or does not fit): the caller decides — a stored value
    fails closed, a draft's run names nothing."""
    from widgets import hooks
    if not name:
        return fold
    mod, _, fn = name.rpartition(".")
    if not hooks.has(holder, fn, module=mod or "data"):
        __import__("loguru").logger.warning(f"his_data: {holder} declares the key {name} and has none")
        return None
    key = hooks.resolved(holder, fn, module=mod or "data")              # once: a scan asks it for every value
    return lambda v: None if (k := key(v)) is hooks.NONE else str(k or "")


def _leaves(v, path: list[str]):
    if isinstance(v, (list, tuple)):
        for x in v:
            yield from _leaves(x, path)
    elif not path:
        if isinstance(v, str) and any(ch.isalnum() for ch in v):
            yield v.strip()
    elif isinstance(v, dict):
        yield from _leaves(v.get(path[0]), path[1:])


def his_records(budget_s: float | None = None) -> tuple[list[dict], bool]:
    """([{holder, values: {text form: identifying?}, fields: {text form: {declared field}}, keys: {(holder, key name):
    {owner's key: raw length}}}], cut): one
    entry per ROW of his holders' collections, with the values of its fields declared his, read through the rows door
    (`rows.select`, as `Access.rows` reads them). A value compares by its text form (`fold`), and a value its owner
    keys (`identifying`) also by that key, which identifies alone: the door matches what a draft carries in the same
    forms, never the value as it is stored (INI-083 N13). The identity is the record: the door weighs values by the
    row they come from, never by their shape. `cut` when the budget ran out before every row was read."""
    from widgets import rows as _rows
    t0, out, budget_s = time.monotonic(), [], SCAN_BUDGET_S if budget_s is None else budget_s
    for holder in sorted(access.holders()):
        for coll, cspec in _rows.declared(holder).items():
            fields = access.his_fields(cspec if isinstance(cspec, dict) else {})
            if not fields or str(cspec.get("from") or "") == "view":     # a view is derived: reading it runs the widget
                continue
            names = access.identifying(cspec)
            alone = {f: owner_key(holder, k) for f, k in names.items()}
            carried = access.parts(cspec)
            for r in _rows.select(holder, coll, None):
                if time.monotonic() - t0 > budget_s:
                    return out, True
                vals: dict[str, bool] = {}
                field_of: dict[str, set] = {}
                keys: dict[tuple, dict] = {}
                for f in fields:
                    for v in _leaves(r, f.split(".")):
                        key = (alone[f] or fold)(v) if f in alone else ""      # its owner says
                        key = fold(v) if key is None else key                  # its key failed on it: fails closed
                        if key:
                            keys.setdefault((holder, names[f]), {})[key] = len(v)
                        if (t := fold(v)):
                            vals[t] = vals.get(t, False) or bool(key)
                            field_of.setdefault(t, set()).add(f)
                for f, g in carried.items():                # its part: the value without the row's field it carries
                    for v, c in ((v, c) for v in _leaves(r, f.split(".")) for c in _leaves(r, g.split("."))):
                        if rest := _without(fold(v), fold(c)):
                            vals.setdefault(rest, False)
                            field_of.setdefault(rest, set()).add(f"{f}-{g}")
                if vals:
                    out.append({"holder": holder, "values": vals, "fields": field_of, "keys": keys})
    return out, False


def _without(v: str, part: str) -> str:
    """`v` without its whole-word `part` (both in text form), "" when it does not carry it or nothing is left."""
    t, p = v.split(" "), part.split(" ")
    for i in range(len(t) - len(p) + 1) if part else ():
        if t[i:i + len(p)] == p:
            return " ".join(t[:i] + t[i + len(p):])
    return ""


def _draft_texts(folder: str):
    """(file, its text, decoded, the lines of it the draft inherited) for every text file of the draft; a JSON file
    also as the strings it decodes to, one per line (an escaped «ñ» is still his name), with `decoded` set: its lines
    are not the file's. What it inherited is what the same file of its base already carried (`_base_of`): only the
    rest is the draft's own writing (INI-083 K1)."""
    base = _base_of(folder)
    for top, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith((".", "__"))]
        for name in files:
            rel = os.path.relpath(os.path.join(top, name), folder)
            text, was = _read(os.path.join(top, name)), _read(os.path.join(base, rel)) if base else ""
            yield rel, text, False, set(was.split("\n")) if was else set()
            if name.endswith(".json"):
                try:
                    yield rel, "\n".join(_strings(json.loads(text))), True, set(_strings(json.loads(was))) if was else set()
                except ValueError as e:                   # a JSON that does not parse is level 0's to say
                    __import__("loguru").logger.debug(f"install: {name} is not JSON ({e})")


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()                              # an image reads as noise: it carries no value of his
    except OSError as e:                                  # unread: no text of its own, said in the log
        __import__("loguru").logger.debug(f"his_data: {path} unread ({e})")
        return ""


def _strings(obj) -> list[str]:
    """Every string a decoded JSON carries, keys included, each as one line (its own newlines folded to spaces)."""
    if isinstance(obj, dict):
        return [x for k, v in obj.items() for x in (*_strings(k), *_strings(v))]
    if isinstance(obj, list):
        return [x for v in obj for x in _strings(v)]
    return [" ".join(obj.split("\n"))] if isinstance(obj, str) else []


def _base_of(folder: str) -> str:
    """The widget this draft was taken from, read where it is installed (the catalog), never in the draft — and only
    while it is still the revision the draft's `.base` names; otherwise "" and every line is the draft's own (fails
    closed). A new widget has no base: all of it is its writing (INI-083 K1)."""
    from widgets import install, paths
    src = paths.dir_for(os.path.basename(os.path.abspath(folder))) or ""
    named = _read(os.path.join(folder, install.BASE)).strip()
    return src if src and named and install.revision(src) == named else ""


def _edge(ch: str) -> bool:
    """Is a value's edge character one that ends a word only where a non-word character follows? A digit, or a letter
    of a script that writes case (Latin, Greek, Cyrillic…), whose words are spaced. A script without case (Han, Kana,
    Thai…) runs words together: there a value stands at any position."""
    return ch.isdigit() or (ch.isalpha() and ch.lower() != ch.upper())


def _pattern(values) -> re.Pattern | None:
    """The values that stand at ANY position (an edge in a script without case: Han, Kana, Thai… run words together)."""
    return re.compile("|".join(re.escape(v) for v in sorted(values, key=len, reverse=True))) if values else None


def _spans(toks: list[str], longest: int):
    """Every run of whole tokens up to `longest` characters, joined by one space: what a value is looked up as."""
    for i in range(len(toks)):
        run = toks[i]
        if len(run) <= longest:
            yield run
        for j in range(i + 1, len(toks)):          # by index: a slice would copy a long line at every word
            run += " " + toks[j]
            if len(run) > longest:
                break
            yield run


#: What the door says when a pass could not finish: it refuses, since what it did not compare is not clean.
UNFINISHED = ("his data could not be compared with this draft within {s} s — nothing was installed: what was not "
              "compared is never taken as clean")


def _record(hits: set, fields: dict) -> bool:
    """Do the values of one row found in a draft make his record? Two of them from two DIFFERENT declared fields (a name
    and a door number). Two values of one field (two service numbers, a list of cities) are each judged by its own key:
    when the owner said a value names nobody, two of them together name nobody either (INI-083 A4)."""
    return any(v != w and not (fields[v] == fields[w] and len(fields[v]) == 1) for v in hits for w in hits)


def copied(folder: str, budget_s: float | None = None) -> tuple[str, bool]:
    """(why the draft may not be installed, the pass was cut). One pass over his records, outside the install lock:
    refused for one value of a field declared identifying on its own, for two values of one row that come from two of
    its DECLARED FIELDS (`_record`; two values of one field are judged each by its own key), and for a pass that
    could not finish (`UNFINISHED`) — the clock is read inside a line too: minified code or a re-dumped JSON is one
    line. The draft is read in the forms his values compare by (`his_records`): its runs of words folded (`fold`), and
    every run asked to each owner's key — never the value as it is stored. A value is a run of whole words, save one
    whose edge is in a script without case, which stands anywhere. The value is never said nor logged."""
    records, cut = his_records()
    if cut:
        return UNFINISHED.format(s=SCAN_BUDGET_S), True
    t0, budget = time.monotonic(), PASS_BUDGET_S if budget_s is None else budget_s
    late = UNFINISHED.format(s=budget)
    rows_of: dict[str, list[int]] = {}
    keyed: dict[tuple, dict] = {}
    for i, r in enumerate(records):
        for v in r["values"]:
            rows_of.setdefault(v, []).append(i)
        for name, ks in (r.get("keys") or {}).items():
            idx = keyed.setdefault(name, {"rows": {}, "longest": 0})
            for k, n in ks.items():
                idx["rows"].setdefault(k, []).append(i)
                idx["longest"] = max(idx["longest"], n + n // 2 + 4)
    if not rows_of:
        return "", False
    anywhere = _pattern([v for v in rows_of if not (_edge(v[0]) and _edge(v[-1]))])
    starts: dict[str, set] = {}                 # a value is looked up where its first word stands, at its own length
    for v in rows_of:
        w = v.split(" ")
        starts.setdefault(w[0], set()).add(len(w))
    seen: dict = {}
    wrote: dict = {}                            # per row, its values found in what the draft WROTE
    keys = {name: owner_key(*name) or fold for name in keyed}
    memo: dict[tuple, str] = {}                 # a draft repeats its words: each run is asked once per key

    def key(name, span):
        if (name, span) not in memo:
            memo[(name, span)] = keys[name](span) or ""
        return memo[(name, span)]

    def said(where, i):
        return (f"{where} carries his data from {records[i]['holder']}: a widget shows his data by reading it (declared "
                "in `uses`, read with `access.of(...)`), never as a copy in its files — nothing was installed")

    def runs(toks, most):
        for n, run in enumerate(_spans(toks, most)):
            if n % 4096 == 0 and time.monotonic() - t0 > budget:
                raise TimeoutError
            yield run
    try:
        for rel, text, decoded, inherited in _draft_texts(folder):
            for n, line in enumerate(text.split("\n"), 1):
                where, folded, own = (rel if decoded else f"{rel}:{n}"), fold(line), line not in inherited
                toks = folded.split(" ")
                hits = [s for i, t in enumerate(toks) for n in starts.get(t, ()) if (s := " ".join(toks[i:i + n])) in rows_of]
                hits += [m.group(0) for m in anywhere.finditer(folded)] if anywhere else []
                for v in hits:                   # K2: inherited text alone never refuses; it pairs with what was written
                    for i in rows_of[v]:
                        kinds, mine = seen.setdefault(i, set()), wrote.setdefault(i, set())
                        kinds.add(v)
                        mine.update({v} if own else ())
                        if (own and records[i]["values"][v]) or any(_record({w, x}, records[i]["fields"])
                                                                    for w in mine for x in kinds):
                            return said(where, i), False
                raw = [t for t in (_trim(w) for w in line.split()) if t] if own else []
                for name, idx in keyed.items():
                    for span in runs(raw, idx["longest"]):
                        if (k := key(name, span)) and k in idx["rows"]:
                            return said(where, idx["rows"][k][0]), False
                if time.monotonic() - t0 > budget:
                    raise TimeoutError
    except TimeoutError:
        return late, True
    return "", False
