"""The media double a sandbox engine loads for the conditional-pick suite (INI-090 S5; `tests.conversation.e2e.pick_suite`).

Loaded by Python at start-up because the suite puts this folder first on the sandbox's PYTHONPATH; inert unless
`ZAELAR_MEDIA_FIXTURE` names a file. When it does, the two catalogue doors answer that file's rows instead of the
network — the video door (`search.video._page`, the results page) and the music catalogue
(`connectors.music.catalog.search`) — and the music players record what they were asked to play instead of playing it,
so a red result is the engine's, never the network's. The file is read at every call: the suite rewrites it between
cases. Dates are the provider's own relative stamps, so they are relative to the sandbox's clock.
"""
from __future__ import annotations

import importlib.abc
import importlib.machinery
import json
import os
import sys

_FIXTURE = os.environ.get("ZAELAR_MEDIA_FIXTURE", "").strip()


def _rows() -> dict:
    try:
        with open(_FIXTURE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _patch_video(mod) -> None:
    mod._page = lambda query, n, latest, accept_language, **kw: list(_rows().get("videos") or [])[:n]
    mod._browser = lambda query, n, latest: []


def _patch_catalog(mod) -> None:
    def search(query, limit=8):
        m = _rows().get("music") or {}
        return {"tracks": list(m.get("tracks") or []), "albums": list(m.get("albums") or []), "artists": [],
                "playlists": [], "shows": [], "source": "itunes", "query": query}
    mod.search = search
    mod.context = lambda uri: {}


def _patch_music(mod) -> None:
    def _played(uri: str):
        path = _FIXTURE + ".played"
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(uri + "\n")
        from connectors.music.base import MusicResult
        return MusicResult(ok=True, provider="double", action="play")

    mod.play_whole = lambda uri, name="", kind="", *, opened=None: _played(uri)
    mod.play_list = lambda items: _played(str(items[0][1] or items[0][0]) if items else "")


_PATCHES = {"search.video": _patch_video, "connectors.music.catalog": _patch_catalog, "connectors.music": _patch_music}


class _After(importlib.abc.MetaPathFinder):
    """Patches a module right after it is executed, wherever it is first imported from."""

    def find_spec(self, name, path, target=None):
        if name not in _PATCHES:
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is None or spec.loader is None:
            return spec
        run = spec.loader.exec_module

        def exec_module(module, _run=run, _name=name):
            _run(module)
            _PATCHES[_name](module)
        spec.loader.exec_module = exec_module
        return spec


if _FIXTURE:
    sys.meta_path.insert(0, _After())
