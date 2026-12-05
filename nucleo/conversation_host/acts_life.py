"""The `Tools` port's acts on a widget's LIFE and on pictures (INI-078 F2 step 7), each to the door that already does it:

  build     a widget to build or change: an errand of kind `code` through the one errand gateway — it starts as his
            sure order only when the bounded reader reads HIS words of this turn as asking for it (`request/asked`);
            anything else asks his yes once at the dispatch door (C4)
  delete    a widget deleted, and `restore` one back to its shipped version: his yes asked on its ROW through the one
            asker (`consent_ask.ask_consent`, kind `delete`/`restore`); his yes runs it — never here
  alias     a name a widget opens by, added or removed (`widgets.aliases`, its collision guard included)
  images    pictures of something, found and shown in their viewer (`flash.image_turn.voice_turn`)

The questions are the language pack's own lines, the widget resolved by its declared names (`widget_read.resolve`).
"""
from __future__ import annotations

from conversation.ports import ToolResult
from nucleo.conversation_host.acts import _asked


def _line(key: str, **kw) -> str:
    from i18n import langs
    return str(getattr(langs.current_language(), key, "") or "").format(**kw)


def _named(args: dict) -> str | None:
    from widgets import read as widget_read
    return widget_read.resolve(str(args.get("widget") or ""))


def _one_of_his(request: str) -> str:
    """The widget he already has that the request NAMES (by name or alias), "" for none or for a tie (`name_it`).
    Never by context: the host's field the reader is given, never the request's text."""
    from widgets import runtime
    hit = runtime.identify(request) or {}
    return "" if hit.get("by_context") else str(hit.get("match") or "")


def name_it(args: dict) -> ToolResult | None:
    """Widget work whose request names TWO widgets of his alike, the call naming none: the call comes back with the
    candidates, to be made again naming one — a build writes, and the first of a tie is nobody's choice. None = go on."""
    from nucleo.request import kind as _kind
    from widgets import runtime
    if str(args.get("kind") or "").strip() not in (_kind.BUILD, _kind.CHANGE) or _named(args):
        return None
    hit = runtime.identify(str(args.get("request") or "")) or {}
    if hit.get("by_context") or hit.get("match") or not hit.get("ambiguous"):
        return None
    ids = [str(c.get("id") or "").split("::", 1)[0] for c in hit.get("candidates") or [] if isinstance(c, dict)]
    return ToolResult("failed", {"reason": "name_the_widget", "field": "widget", "candidates": [i for i in ids if i]})


def _widget_of(args: dict, request: str) -> tuple[str, str]:
    """(the id of the widget this build is about, the one of HIS it names or ""): one he has — named by the call or by
    his request — else the id a new one is born with (the name the call gives it, else one cut from the request)."""
    from widgets import generator_folders as folders
    named = str(args.get("widget") or "").strip()
    his = (_named(args) if named else "") or _one_of_his(request) or ""
    target = his.split("::", 1)[0]
    if his and target == folders.safe_id(target):
        return target, his
    return folders.safe_id(named) or folders._concise_id(request), ""


def born_with(ctx: dict, args: dict) -> dict:
    """An errand's context with the widget it BUILDS, when the model's call says it is widget work (`start_task` of
    that kind): a new widget always, a change only of one of his (else it is a project of his, not a widget)."""
    from nucleo.request import kind as _kind
    work = str((ctx.get(_kind.KEY) or {}).get("choice") or "")
    target, his = _widget_of(args, str(args.get("request") or "")) if work in (_kind.BUILD, _kind.CHANGE) else ("", "")
    if not (target and (work == _kind.BUILD or his)):
        return ctx
    # …and what he will look at is that widget, whatever surface the call named: a sheet's surface opens a results
    # sheet and a research brief, and the row is then judged as a search
    return {**ctx, "kind": "code", "widget": target, "surface": "widget"}


def _build(args: dict) -> ToolResult:
    """A widget built or changed is a TASK like any other, born with the widget it builds (`kind: code`, `widget`):
    that datum picks its playbook, its folder and its end state. One row per widget: while one builds it, what he
    says about it is handed to that row."""
    from nucleo.acts import errand
    from nucleo.request import kind as _kind
    if not (request := str(args.get("request") or "").strip()):
        return ToolResult("failed", {"reason": "no_request"})
    from nucleo.conversation_host import routing
    from nucleo.dispatch import confirm
    from nucleo.request import asked
    flagged = args.get("change") is True or str(args.get("change")).lower() == "true"
    if (tie := name_it({**args, "kind": _kind.CHANGE})) is not None:
        return tie
    target, wid = _widget_of(args, request)
    if not target:
        return ToolResult("failed", {"reason": "name_the_widget", "field": "widget"})
    if (row := confirm.building(target)):
        from nucleo.conversation_host import acts_tasks
        return acts_tasks._say_one(row, {"text": request})
    work = _kind.CHANGE if flagged or wid else _kind.BUILD
    # his SURE order is what the bounded reader reads in HIS words of this turn — never the model's call (V2-950): a
    # remark about a widget («the timer looks dull») rewrote it with no question. Else the start gate asks once (C4).
    sure = asked.read(routing.said(), "change_widget" if work == _kind.CHANGE else "build_widget", widget=wid) \
        == asked.REQUESTED
    tid = errand.escalate_to_slowbrain(request, context={
        "origin": "conversation", "kind": "code", "widget": target, _kind.KEY: {"choice": work, "confidence": 1.0},
        **({_kind.SURE: True} if sure else {}),
        "errand_class": {"choice": "none", "confidence": 1.0}})                 # a card built for him: nothing leaves
    return ToolResult("ok" if tid else "rejected", {"task": tid} if tid else {"reason": "not started"})


def _delete(args: dict) -> ToolResult:
    wid = _named(args)
    if not wid:
        return ToolResult("failed", {"reason": "no_such_widget", "named": args.get("widget")})
    return _asked(wid, "delete", {}, q := _line("widget_delete_confirm_named", wid=wid), text=q, kind="delete")


def _restore(args: dict) -> ToolResult:
    from widgets import lifecycle
    wid = lifecycle.restorable_id(str(args.get("widget") or ""))
    if not wid:
        return ToolResult("failed", {"reason": "nothing_to_restore", "say": _line("widget_restore_nothing")})
    return _asked(wid, "restore", {}, q := _line("widget_restore_confirm", wid=wid), text=q, kind="restore")


def _alias(args: dict) -> ToolResult:
    from widgets import aliases
    wid, alias = _named(args), str(args.get("alias") or "").strip()
    if not wid or not alias:
        return ToolResult("failed", {"reason": "which_widget_or_name"})
    res = (aliases.remove if str(args.get("op") or "") == "remove" else aliases.add)(wid, alias)
    return ToolResult("ok" if res.get("ok") else "failed", {"widget": wid, "alias": alias, **{
        k: v for k, v in res.items() if k != "ok" and isinstance(v, (str, int, bool))}})


def _images(args: dict, src: str = "") -> ToolResult:
    import asyncio

    from nucleo.acts import images as image_turn
    req = image_turn.request_from([{"name": "show_images", "args": args}]) | {"src": src}
    if not req["query"]:
        return ToolResult("failed", {"reason": "no_query"})
    parte, line = asyncio.run(image_turn.voice_turn(req, silent=True))
    ok = (parte or {}).get("ok") is True             # a part that does not say ok is no success
    return ToolResult("ok" if ok else "failed", {"say": line or "", "query": req["query"]})


DOORS = {f.__name__.lstrip("_"): f for f in (_build, _delete, _restore, _alias, _images)}   # each door by its op


def run(op: str, args: dict, effect_id: str | None = None) -> ToolResult:
    door = DOORS.get(op)
    if door is None:
        return ToolResult("rejected", {"reason": "unknown_door", "op": op})
    args = args if isinstance(args, dict) else {}
    if door is _images:                          # it mounts the viewer: signed with the act's reservation
        return _images(args, src=f"turn:{effect_id or 'show_images'}")
    return door(args)
