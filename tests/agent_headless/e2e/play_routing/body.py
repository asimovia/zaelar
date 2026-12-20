"""Hold a sandbox send after reservation, before the engine's final authorization check."""
import asyncio
import os
import runpy
import time
from pathlib import Path


def hold_dispatch(dispatch, flag: Path):
    async def held(action, payload, rec, claim):
        from nucleo.request import send_receipt

        if claim and flag.exists() and send_receipt.is_send({"action": action, "payload": payload}):
            from nucleo.workers import task_record

            # Both processes share the host monotonic clock. The driver needs this exact
            # effect and the remaining budget, which a generic reservation cannot prove.
            deadline = time.monotonic() + 45
            task_record.trace(rec.uid, {}, "held", "bench", effect_id=claim.effect, deadline=deadline)
            # Leave the event loop free for the next turn. Never dispatch on timeout.
            async def wait():
                while flag.exists():
                    await asyncio.sleep(0.05)

            await asyncio.wait_for(wait(), timeout=deadline - time.monotonic())
        return await dispatch(action, payload, rec, claim)

    return held


if __name__ == "__main__":
    from nucleo.cli import worker_api

    worker_api._dispatch = hold_dispatch(worker_api._dispatch, Path(os.environ["ROUTING_HOLD"]))
    runpy.run_module("server", run_name="__main__", alter_sys=True)
