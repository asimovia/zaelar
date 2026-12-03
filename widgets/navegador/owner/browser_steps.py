"""`TaskBrowser`'s actions (`_StepsMixin`): one step of whoever drives the tab, every route that reaches the mouse
or the keyboard behind the one door (`click_gate.may_act`: an act its driver DECLARES as a commit is decided by his
rules and his words on the task; nothing here waits for him or speaks to him). The owner's state and every name are
read through the package (`_o.<name>`), so a patch on `owner` governs every call.
"""

import asyncio
import random

from nucleo.errors import brief as _brief
from widgets.navegador import click_gate as _click_gate

from widgets.navegador import owner as _o


class _StepsMixin:
    """`TaskBrowser`'s actions: one step of whoever drives the tab, behind the one door."""

    async def agent_act(self, action: str, args: dict) -> tuple[bool, str]:
        page = await self.ensure()
        try:
            # A step that reaches the mouse or the keyboard and that its driver DECLARED as a commit crosses the one
            # door BEFORE anything moves; an undeclared step is a step of the browsing and runs.
            if action in ("click", "click_at", "type", "type_at", "press"):
                ok, why = _click_gate.may_act(self.task_id, args)
                if not ok:
                    return False, why
            if action == "navigate":
                await self._goto(_o._normalize_url(str(args.get("url", ""))))
                # V2-152: reaching a page is a MILESTONE (what the task DID, not every click); in the worker-driven
                # path nothing else appends one, so `steps`/`last_event` would stay empty for «¿cómo va?».
                from widgets.navegador import tasks
                tasks.milestone(self.task_id, f"🌐 abrió {page.url[:120]}")
                return True, f"navegado a {page.url}"
            if action == "scroll":
                try:
                    await page.mouse.wheel(0, float(args.get("dy", 600)))
                    await asyncio.sleep(0.2)
                except Exception:
                    pass
                await self._capture()
                return True, "desplazado"
            if action == "press":
                key = str(args.get("key", "Enter")) or "Enter"
                try:
                    await page.keyboard.press(key)
                    await asyncio.sleep(0.5)
                except Exception:
                    pass
                await self._capture()
                return True, "tecla pulsada"
            if action in ("click_at", "type_at"):
                return await self._act_by_vision(page, action, args)
            ref = int(args.get("ref", 0))
            h = self.refs.get(ref)
            if h is None:
                # V2-248 — an expired ref says how to RECOVER (look again), not only what happened. Deliberately NOT
                # retried with the new snapshot: numbers are ASSIGNED per look, so 26 there is a different element.
                return False, _o._stale_ref_reason(ref, self.refs, getattr(self, "refs_url", ""),
                                                getattr(page, "url", "") or "")
            if action == "click":
                await _o._human_click_handle(page, h, self.mouse)
                await asyncio.sleep(0.7)
                await self._reap_popups()                     # TASK 3: absorb/close popups → no accumulated tabs
                await self._capture()
                return True, "clic hecho"
            if action == "type":
                _submit = bool(args.get("submit"))
                await _o._human_type_handle(page, h, str(args.get("text", "")), _submit, self.mouse)
                await asyncio.sleep(0.6)
                await self._capture()
                return True, "texto escrito"
            if action == "select_option":
                # NATIVE <select>: cannot be filled with type/click_at (the native popup is not scrapeable).
                # Playwright `select_option` resolves it by LABEL (visible text), value, or index. Without this, a
                # required form dropdown (ITV cancellation reason, dates...) BLOCKS the worker → timeout.
                val = str(args.get("value") or args.get("text") or args.get("label") or "").strip()
                idx = args.get("index")
                try:
                    if idx is not None:
                        await h.select_option(index=int(idx))
                    else:
                        try:
                            await h.select_option(label=val)
                        except Exception:
                            await h.select_option(val)   # value or generic label (fallback)
                except Exception as e:  # noqa: BLE001
                    return False, f"no pude seleccionar «{val or idx}» en el desplegable: {_brief(e, 80)}"
                await asyncio.sleep(0.4)
                await self._capture()
                return True, f"opción «{val or idx}» seleccionada"
        except Exception as e:
            return False, f"{type(e).__name__}: {_brief(e, 120)}"
        return False, f"acción desconocida: {action}"

    async def _act_by_vision(self, page, action: str, args: dict) -> tuple[bool, str]:
        """`click_at`/`type_at`: act on a point of the screenshot (the VISION route); `agent_act` already asked the
        door, as for every route that reaches the mouse or the keyboard."""
        x, y = float(args.get("x", 0)), float(args.get("y", 0))
        self._emit("vision_" + ("click" if action == "click_at" else "type"), f"{int(x)},{int(y)}")
        await _o._human_click_at(page, x, y, self.mouse)
        if action == "type_at":
            await page.keyboard.type(str(args.get("text", "")), delay=random.randint(40, 120))
            if bool(args.get("submit")):
                await asyncio.sleep(random.uniform(0.2, 0.5))
                await page.keyboard.press("Enter")
        await asyncio.sleep(0.7)
        await self._reap_popups()
        await self._capture()
        return True, ("clic" if action == "click_at" else "texto") + " (visión) hecho"
