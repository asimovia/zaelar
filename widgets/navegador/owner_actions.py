"""The browser's ACTIONS: plain browsing and the page gestures the operator and
the agent drive — search, step, scroll, click, type, press — plus the YouTube exception (V2-778 F1, 2026-10-01).
Every module-level name is read through the owner (`_o.<name>`), so a patch on `owner` still governs every call.
"""
from __future__ import annotations

from widgets.navegador import owner as _o
from widgets.say import say


async def _browse(task_id: str, mode: str, url: str, q: str) -> None:
    """Simple navigation for one task/tab (browse, no automation loop) → its vertical card shows the screenshot + bar.
    Reuses TaskBrowser (one tab per task, same window). Does not raise."""
    if not task_id:
        return
    from . import tasks
    tb = _o._task_browsers.get(task_id) or _o.TaskBrowser(task_id)
    _o._task_browsers[task_id] = tb
    tasks.set_status(task_id, "working")
    tasks.set_phase(task_id, "abriendo", True)
    try:
        if mode == "search":
            await tb.search(q or url)
        elif mode == "youtube":
            await tb.open_youtube(q, url)
        else:
            await tb.open_target(url or q)
    except Exception as e:  # noqa: BLE001
        tasks.milestone(task_id, f"⚠️ {_o._brief(e, 120)}")
    tasks.set_status(task_id, "open")
    tasks.set_phase(task_id, "abierto", False)


async def _close_task(task_id: str) -> None:
    """Close a task tab and mark it cancelled (when closing its card or by operator command)."""
    from . import tasks
    tb = _o._task_browsers.pop(task_id, None)
    if tb:
        await tb.close()
    if not tasks.is_cancelled(task_id) and tasks.get(task_id).get("status") in ("queued", "working", "needs_input"):
        tasks.cancel(task_id)


async def _search(q: str) -> None:
    if not q:
        return
    await _o._goto(_o._SEARCH_URL.replace("{q}", _o.quote_plus(q)), query=q)


async def _step(direction: str) -> None:
    page = await _o._ensure_page()
    _o._write(loading=True)
    try:
        if direction == "back":
            await page.go_back(wait_until="domcontentloaded")
            _o._idx = max(0, _o._idx - 1)
        else:
            await page.go_forward(wait_until="domcontentloaded")
            _o._idx = min(len(_o._hist) - 1, _o._idx + 1)
        await _o.asyncio.sleep(0.3)
    except Exception:
        pass
    await _o._capture()


async def _scroll(dy: float) -> None:
    page = await _o._ensure_page()
    try:
        await page.mouse.wheel(0, dy)
        await _o.asyncio.sleep(0.2)
    except Exception:
        pass
    await _o._capture()


async def _click(x: float, y: float) -> None:
    page = await _o._ensure_page()
    _o._write(loading=True)
    _o._emit("click", f"{int(x)},{int(y)}")
    try:
        await page.mouse.click(x, y)
        await _o.asyncio.sleep(0.6)                       # let a navigating click settle
    except Exception as e:
        _o._write(loading=False, error=say("navegador", "click_failed_why", "Couldn't click: {why}", why=_o._brief(e, 160)))
        return
    if page.url and (not _o._hist or page.url != _o._hist[_o._idx if 0 <= _o._idx < len(_o._hist) else -1]):
        _o._hist = _o._hist[:_o._idx + 1] + [page.url]          # a click that navigated pushes to history
        _o._idx = len(_o._hist) - 1
    await _o._capture()


async def _type(text: str) -> None:
    page = await _o._ensure_page()
    try:
        await page.keyboard.type(text, delay=15)
    except Exception:
        pass
    await _o._capture()


async def _press(key: str) -> None:
    page = await _o._ensure_page()
    _o._write(loading=True)
    try:
        await page.keyboard.press(key or "Enter")
        await _o.asyncio.sleep(0.6)
    except Exception:
        pass
    await _o._capture()


# ── YouTube (embedded player, not screenshot) ────────────────────────────────────────────────────────────────
async def _youtube(q: str, url: str) -> None:
    yid = _o._youtube_id(url) or (url if _o.re.fullmatch(r"[0-9A-Za-z_-]{11}", url or "") else "")
    if yid:
        await _o._show_youtube(yid, "")
        return
    if not q:
        return
    # Resolve the first search video with Chromium (no API key): scrape "videoId" from the results HTML.
    page = await _o._ensure_page()
    _o._write(loading=True, error="")
    _o._emit("yt_search", q)
    try:
        await page.goto(f"https://www.youtube.com/results?search_query={_o.quote_plus(q)}",
                        wait_until="domcontentloaded")
        await _o._dismiss_overlays(page)
        await _o.asyncio.sleep(0.5)
        html = await page.content()
    except Exception as e:
        _o._write(loading=False, error=say("navegador", "youtube_failed_why", "Couldn't search YouTube: {why}", why=str(e)[:160]), rev=_o._bump_rev())   # a fresh outcome
        return
    m = _o._YT_ID_RE.search(html)
    if m:
        await _o._show_youtube(m.group(1), q)
    else:
        await _o._capture()                               # no id → at least show the results as a page


async def _show_youtube(video_id: str, title: str) -> None:
    url = f"https://www.youtube.com/watch?v={video_id}"
    _o._hist = _o._hist[:_o._idx + 1] + [url]
    _o._idx = len(_o._hist) - 1
    _o._write(mode="youtube", url=url, title=title or "YouTube", youtube_id=video_id,
           youtube_title=title, loading=False, error="", rev=_o._bump_rev(), wall="none", query=str(title or ""))
    _o._emit("youtube", video_id, title=title)
