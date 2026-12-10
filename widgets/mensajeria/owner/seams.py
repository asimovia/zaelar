#
# owner/seams.py — the small doors the messaging owner talks through: the operator note, the secret scan a
# model-composed text passes before it leaves, the origin of an incoming message, and the outbox bookkeeping
# (settling a send, recording the body it left with).
#
from loguru import logger

from connectors.messaging import store as msgstore


def _note(text: str) -> None:
    """Tell the operator a failure he cannot see any other way — the same seam the connectors use for a send that did
    not go out: a matter of the order, said once out of turn (V2-851 F4). The order carries no task id at this seam,
    so the notice is of kind `messaging`, the fact its identity (`task_event.identity`)."""
    from nucleo.events import task_event
    task_event.told(text, kind="messaging", ok=False)


def _scrub(text: str) -> tuple[str, str]:
    """The last door before a MODEL-composed text leaves toward somebody outside (V2-683). Returns `(text, "")`
    when clean and `(text, what)` when not, and the caller does not send.

    It FAILS CLOSED and never redacts-and-sends: a secret in a model's text for a third party is a mistake or an
    injection, answered by stopping. Same detector (`memory/secrets.py`) the cluster's outbound scan runs."""
    try:
        from memory import secrets as _secrets
        found = _secrets.detect(text or "")
    except Exception as e:  # noqa: BLE001 — a scan that could not run is not a licence to send
        logger.warning(f"mensajeria: no pude revisar el texto saliente ({e!r}) — no se envía")
        return (text, "un texto que no he podido revisar")
    if found:
        kinds = sorted({str(getattr(f, "kind", "") or "un secreto") for f in found})
        return (text, ", ".join(kinds))
    return (text, "")


def _origin(m: dict) -> tuple[str, str | None]:
    if m.get("isGroup"):
        return (m.get("senderName") or "?", m.get("chatName") or "grupo")
    return (m.get("senderName") or "?", None)


def _reached_other(ev: dict) -> dict | None:
    """The person a receipt's chat belongs to, when the directory says it is SOMEBODY ELSE than the person of its
    order ({id, name}); None when they are the same, or either one is not known (an address that becomes its real key
    is the good case, `_repoint_fresh`). People are compared by id, never their chats. Never raises."""
    try:
        from widgets.contactos import record
        row = next((r for r in msgstore.load().get("outbox") or []
                    if isinstance(r, dict) and r.get("ref") == ev.get("ref")), None) or {}
        want = str(row.get("contactId") or "")
        got = record.owner(str(ev.get("platform") or ""), ev.get("chatId")) if want else None
        if got and str(got.get("id") or "") and str(got["id"]) != want:
            return {"id": str(got["id"]), "name": str(got.get("name") or "")}
    except Exception as e:  # noqa: BLE001
        logger.info(f"mensajeria: the receipt's person was not compared ({type(e).__name__})")
    return None


def _settle(ref, ok: bool, reason: str = "", *, retried: bool = False, reached: dict | None = None,
            part: str = "") -> None:
    """Settle the card's outbox row for the send `ref` (V2-819). Never raises: bookkeeping is not the send."""
    try:
        from widgets.messages import sent as _sent
        with msgstore.mutating():
            db = msgstore.load()
            if _sent.outbox_settle(db, ref, ok, reason, retried=retried, reached=reached, part=part):
                msgstore.save(db)
    except Exception as e:  # noqa: BLE001
        logger.info(f"mensajeria: outbox row {ref} not settled ({type(e).__name__}: {e})")


def _repoint_fresh(ev: dict) -> None:
    """He wrote from a conversation opened EMPTY (`active_chat.fresh`) whose key was an address; the platform's
    receipt of that send names the chat by its own id. The pointer follows it — the same conversation, now by its
    real key — so what he sent and what comes back are in front of him, and the list has ONE row. Only while that
    empty conversation is STILL the one open: if he left before the receipt came there is nothing to re-point, on
    purpose — the message then shows in its own row of the list, by the real key. Never raises."""
    try:
        with msgstore.mutating():
            db = msgstore.load()
            active = db.get("active_chat") or {}
            row = next((r for r in db.get("outbox") or [] if isinstance(r, dict) and r.get("ref") == ev.get("ref")), None)
            if not (active.get("fresh") and row and ev.get("chatId") is not None and active.get("platform") == ev.get("platform")
                    and str(row.get("chatId")) == str(active.get("chatId"))):
                return
            db["active_chat"] = {"platform": active["platform"], "chatId": ev["chatId"]}
            msgstore.save(db)
    except Exception as e:  # noqa: BLE001
        logger.info(f"mensajeria: the open conversation did not follow its receipt ({type(e).__name__})")


def _land_in_created(platform: str, row: dict) -> None:
    """The echo of a group he ordered from «Nuevo grupo»: the conversation of that group opens (`picker.created`).
    Never raises."""
    try:
        from widgets.mensajeria import picker
        with msgstore.mutating():
            db = msgstore.load()
            if picker.created(db, platform, row):
                msgstore.save(db)
    except Exception as e:  # noqa: BLE001
        logger.info(f"mensajeria: the new group was not opened on its echo ({type(e).__name__})")


def _settle_parts(ref, keys) -> None:
    """Cross the parts a connector says are done off the outbox row of the order `ref` (V2-965). Never raises."""
    try:
        from widgets.messages import sent as _sent
        with msgstore.mutating():
            db = msgstore.load()
            if _sent.outbox_part_done(db, ref, keys):
                msgstore.save(db)
    except Exception as e:  # noqa: BLE001
        logger.info(f"mensajeria: outbox row {ref} parts not crossed off ({type(e).__name__}: {e})")


def _settle_gone(ref, platform: str, chat_ids) -> None:
    """Cross the chats a connector says are gone off the outbox row of the order `ref`. Never raises."""
    try:
        from widgets.messages import sent as _sent
        with msgstore.mutating():
            db = msgstore.load()
            if _sent.outbox_gone(db, ref, platform, chat_ids):
                msgstore.save(db)
    except Exception as e:  # noqa: BLE001
        logger.info(f"mensajeria: outbox row {ref} not crossed off ({type(e).__name__}: {e})")


def _record_left(ev: dict) -> None:
    """The body a send of this card LEFT with (V2-807), on the timeline (`sent.left_event`): what was sent is
    then read from the record, never rebuilt from the conversation that wrote it."""
    from widgets.messages import sent as _sent
    rec = _sent.left_event(ev)
    if rec is None:
        return
    try:
        from voice.observer import emit
        emit("widget", "sent", text=rec["text"], extra={"id": "mensajeria", **rec["extra"]})
    except Exception as e:  # noqa: BLE001 — bookkeeping never breaks the owner's loop
        logger.info(f"mensajeria: the sent body was not recorded ({type(e).__name__}: {e})")


def _offer_after_failure(ev: dict) -> list[str]:
    """A send that did not leave: the contact's OTHER channels whose link is up, kept on its outbox row and said to
    him once as an OFFER. Nothing is resent — a message to a third party through another channel is his decision.
    [] when the order names no known contact, or none of the contact's other channels is connected. Never raises."""
    try:
        from widgets import directory
        from widgets.messages import sent as _sent
        from widgets.messages.outbound import targets
        ev = ev if isinstance(ev, dict) else {}
        plat = str(ev.get("platform") or "").strip().lower()
        cid = str(ev.get("contactId") or "").strip()
        contact = next((c for c in directory._contacts() if cid and str(c.get("id") or "") == cid), None) \
            or directory.find_by_channel(plat, ev.get("chatId") or ev.get("to"))
        if not contact:
            return []
        with msgstore.mutating():
            db = msgstore.load()
            alts = targets.alternatives(contact, targets.connected_platforms(db), directory, but=plat)
            if not alts:
                return []
            ref = str(ev.get("ref") or "")
            for r in db.get("outbox") or []:
                if isinstance(r, dict) and ref and r.get("ref") == ref:
                    r["offer"] = list(alts)
                    msgstore.save(db)
                    break
        name = str(contact.get("name") or ev.get("name") or "")
        chans = ", ".join(targets.label(p) for p in alts)
        from .. import owner as _f            # the facade: a patch on `owner._note` governs this line too
        _f._note(f"[SISTEMA] El mensaje a {name} por {targets.label(plat)} no ha salido. Puedo escribirle por {chans}, "
              f"que sí está conectado: ofréceselo al operador y NO lo reenvíes hasta que él lo diga.")
        return alts
    except Exception as e:  # noqa: BLE001 — an offer that cannot be computed is not the failure
        logger.info(f"mensajeria: no offer after the failed send ({type(e).__name__}: {e})")
        return []
