"""The sandbox's body for the open-question bench: the server, with the bench's voice process as its voice.

    python -m tests.conversation.benchmarks.open_question.body      (spawned by `sandbox_engine.spawn_engine`)

A body talks to its voice process through two doors: the voice process posts the session's facts to
`/api/voice/child/events` with the token the body handed it when it started it, and the body says its lines through
that process's `/voice/say` (`voice/remote_session.ChildClient`). A sandbox starts no voice process (`ZAELAR_ENGINE`
off), so neither door has a peer. This launcher gives the body the bench's own (`voice.FakeVoice`, at
`ZAELAR_BENCH_VOICE_URL`, with `ZAELAR_BENCH_VOICE_TOKEN`), the way `voice/child_process.py` would when it spawns one,
mounts the voice process's router and the voice lock's (`server/livekit_api.py`: which device holds the voice) the
way a LiveKit engine does (`server/__init__.py`, which a sandbox skips with LiveKit), and then runs the server
unchanged. Nothing of the product is replaced: the ear's facts, the mouth's lines and every
decision between them run the shipped code.
"""
from __future__ import annotations

import os
import runpy


def main() -> None:
    url, token = os.environ["ZAELAR_BENCH_VOICE_URL"], os.environ["ZAELAR_BENCH_VOICE_TOKEN"]
    from voice import child_process, remote_session
    child_process._STATE["token"] = token              # the token this body handed «its» voice process
    remote_session.use_client(remote_session.ChildClient(url, token))
    import server
    from server.voice_child_api import router
    server.app.include_router(router)
    from server.livekit_api import router as lock   # the voice lock a browser takes, so the holder is a device
    server.app.include_router(lock)
    runpy.run_module("server", run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
