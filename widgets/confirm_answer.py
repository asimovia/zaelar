"""Resolve only the named, currently open consent question of this widget.
Both the widget and the cluster tab share the same answer path as voice.
"""
from __future__ import annotations

from fastapi.responses import JSONResponse


async def answer_row(wid: str, ok: bool, emit_confirmed, ask_id: str = "") -> JSONResponse | None:
    from nucleo.request import consent_ask
    if not isinstance(ok, bool):
        return JSONResponse({"ok": False}, status_code=400)
    a = consent_ask.open_for_widget(wid)
    if not ask_id or not a or a.get("ask_id") != ask_id:
        return None
    from nucleo.cli import worker_api
    opts = a.get("options") or ["yes", "no"]
    if not await worker_api.answer_task(a["task_id"], a["ask_id"], opts[0 if ok else 1]):
        return JSONResponse({"ok": False, "error": "no hay confirmación pendiente"}, status_code=409)
    if ok:
        emit_confirmed(wid, str(a.get("question") or "")[:60])
    return JSONResponse({"ok": True, "id": wid, "row": a["task_id"], "ask_id": a["ask_id"],
                         **({"cancelled": True} if not ok else {})})
