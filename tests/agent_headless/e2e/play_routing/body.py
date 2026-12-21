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


def fingerprint(value):
    from hashlib import sha256
    return sha256(value.encode("utf-8")).hexdigest()


def observe_question(ask):
    """Measure the held synthetic payload, never the redacted rendering or the operator's data."""
    def measured(uid, entry, **kwargs):
        from nucleo.circuit import asker
        from nucleo.request import consent_ask
        from nucleo.workers import task_record

        token = ask(uid, entry, **kwargs)
        saved = asker.artefact(uid) if token else {}
        if token and saved.get("ask_id") == token and saved.get("as_asked"):
            _, _, fields = consent_ask.act_of(saved["as_asked"])
            if isinstance(fields.get("text"), str):
                task_record.trace(uid, {}, "prepared", "bench", ask_id=token, body_digest=fingerprint(fields["text"]))
        return token
    return measured


if __name__ == "__main__":
    from nucleo.cli import worker_api

    from nucleo.circuit import asker

    asker.ask = observe_question(asker.ask)
    worker_api._dispatch = hold_dispatch(worker_api._dispatch, Path(os.environ["ROUTING_HOLD"]))
    runpy.run_module("server", run_name="__main__", alter_sys=True)
