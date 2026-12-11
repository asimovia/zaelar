"""What each QUEUE-EDITING action does — remove, move, sort, filter, name, clear (split from `actions.py`)."""
from __future__ import annotations

from . import data as _d
from widgets import result_refs as _rr
from widgets.say import say


def _not_in_queue(vid) -> dict:
    return {"ok": False, "error": "item_not_found", "videoId": vid,
            "message": say("youtube", "say_not_in_list", "I can't find that video in the list.")}


def _a_remove(action, p, db) -> dict:
    """Takes videos out of the QUEUE by their ids (V2-965): one `videoId`, or several in ONE call with `videoIds`
    («remove the last three» — the place he said is turned into ids by `refs`, never read here)."""
    lst = db.get("list") or []
    vids = p.get("videoIds") or ([p["videoId"]] if str(p.get("videoId") or "").strip() else [])
    many = _d._rows_of(lst, vids)
    if not many:
        return _not_in_queue(p.get("videoId") or vids)
    gone, pos = [], int(db.get("pos", -1))
    # Keep `pos` meaning "last played": removing an earlier item shifts everything one left, and removing the CURRENT
    # one leaves pos pointing at the slot BEFORE the next item — so `ended`/`next` (pos+1) play exactly the item that
    # followed the removed one. Playback itself is untouched (like YouTube). Highest first: a pop shifts the rest.
    for i in sorted(many, reverse=True):
        gone.append((lst.pop(i) or {}).get("title"))
        if i <= pos:
            pos -= 1
    db["pos"] = pos
    _d.store.save(_d.WID, db)
    titles = [t for t in gone if t][::-1]
    return {"ok": True, "removed": titles if len(many) > 1 else (titles[0] if titles else ""), "count": len(lst)}


def _a_move(action, p, db) -> dict:
    from . import move_refs as _mv          # which slot, and which half a refusal names (2026-10-11)
    lst = db.get("list") or []
    if not str(p.get("videoId") or "").strip():
        return _mv.refusal("missing_item")
    idx = _d._row_of(lst, p.get("videoId"))
    if idx is None:
        return _not_in_queue(p.get("videoId"))
    # «put X before Y» names the OTHER video by its id, not a slot (video-queue use case, 2026-10-11): the slot is
    # computed after X leaves the list — the model had to do that arithmetic before.
    side = "before" if str(p.get("before") or "").strip() else ("after" if str(p.get("after") or "").strip() else "")
    if side:
        anchor = _d._row_of(lst, p.get(side))
        if anchor is None:
            return _not_in_queue(p.get(side))
        if anchor == idx:
            return {"ok": False, "error": "same_item", "message": say("youtube", "say_same_video", "It's the same video: tell me which goes before which.")}
        to = (anchor - 1 if anchor > idx else anchor) + (1 if side == "after" else 0)
    else:
        to, given = _mv.destination(p, len(lst))        # `to`: a number, an ordinal or an end
        if to is None:
            return _mv.refusal("bad_position" if given else "missing_position")
    if to == idx:            # nothing would change: refused, so the repair reads his sentence instead of «Done.»
        return _mv.refusal("already_there", item=lst[idx].get("title"), position=idx + 1)
    cur = lst[int(db.get("pos", -1))] if 0 <= int(db.get("pos", -1)) < len(lst) else None
    it = lst.pop(idx)
    lst.insert(to, it)
    if cur is not None:                              # pos follows the ITEM that was playing, not the slot
        db["pos"] = lst.index(cur)
    _d.store.save(_d.WID, db)
    return {"ok": True, "moved": it.get("title"), "position": to + 1, "order": [str(x.get("title") or "") for x in lst]}


def _a_sort_list(action, p, db) -> dict:
    by = str(p.get("by") or "title").strip().lower()
    if by not in ("title", "added"):
        return {"ok": False, "error": "bad_sort", "message": "Puedo ordenar por 'title' o por 'added'."}
    lst = db.get("list") or []
    cur = lst[int(db.get("pos", -1))] if 0 <= int(db.get("pos", -1)) < len(lst) else None
    if by == "title":
        lst.sort(key=lambda it: _d._norm(it.get("title")))
    else:
        lst.sort(key=lambda it: (int(it.get("added_at") or 0), int(it.get("added_seq") or 0)))
    if cur is not None:
        db["pos"] = lst.index(cur)
    _d.store.save(_d.WID, db)
    return {"ok": True, "by": by, "count": len(lst)}


def _a_filter_list(action, p, db) -> dict:
    # Display-only: the widget shows the rows matching the text; the list itself never changes.
    db["list_filter"] = str(p.get("q") or p.get("query") or "").strip()
    _d.store.save(_d.WID, db)
    return {"ok": True, "filter": db["list_filter"]}


def _a_name_list(action, p, db) -> dict:
    # Naming is not renaming ANOTHER list: this player has exactly ONE queue, so the name is a field of
    # the card, not an entity. Empty clears it back to the generic title — the same «empty = remove» that
    # `filter_list` already uses, so two list actions do not disagree about what an empty payload means.
    nombre = str(p.get("name") or p.get("title") or "").strip()[:80]
    db["list_name"] = nombre
    _d.store.save(_d.WID, db)
    return {"ok": True, "name": nombre, "count": len(db.get("list") or [])}


def _a_clear_list(action, p, db) -> dict:
    # Empties the LIST only: whatever is playing keeps playing (voice «empty the list» must not cut the
    # video — close is the action that stops playback).
    if not db.get("list") and db.get("search_results"):
        return _rr.nothing_queued()                  # «Hecho» over an empty queue hid the add he asked for
    db["list"] = []
    db["pos"] = -1
    _d.store.save(_d.WID, db)
    return {"ok": True, "count": 0}
