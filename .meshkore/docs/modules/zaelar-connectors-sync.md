---
title: Connector sync — how each connector learns of an outside change, and how fast ours reaches the outside
category: modules
updated: 2026-11-26
owner: ricart
status: current
---

# Connector sync

For every connector and every widget that shows outside data, this page says, from the code:

- **in**: how a change made OUTSIDE the engine reaches the store, the widget on screen, and an engine EVENT the agent
  can react to;
- **suspended**: what survives while the process is not running, and how it catches up;
- **out**: how a write made INSIDE reaches the platform (at once, retried, confirmed);
- **maximum**: what the platform offers, and what it would need;
- **gap**: the difference between today and that maximum.

The roll call of connectors is [`zaelar-connectors-inventory.md`](zaelar-connectors-inventory.md). This page only covers
the timing.

## The shared mechanisms

- **The bus.** Messaging connectors publish what arrived on the bus: `connector.msg`, `connector.msg_out`,
  `connector.read`, `connector.chats` and the rest, all in `connectors/messaging/ingest.py`. The `mensajeria` owner is
  the only writer of the messaging store (`widgets/mensajeria/owner/`). Its beat runs every `MSG_TRIAGE_BATCH`
  seconds (2 by default).
- **The event pump.** The pulse's event beat (`nucleo/events/pump.py`) turns each inbound message into an engine event
  that a waiting errand, a rule or the conversation manager can act on. The incoming event types are `connector.msg`,
  `mail.in`, `cluster.msg` and `cron.due` (`nucleo/events/vocabulary.py`). Every other connector reaches the agent only
  through its widget's store, which emits `widget/data` when it changes (`widgets/store.py`), and through what the
  prompt reads from that store.
- **Passive widget ticks** (`widgets/background.py`). A manifest declares `"background": {"every": …}`. With a screen
  open, the widget ticks at that period. With no screen open, it ticks at most every `background_idle_every_s` (300 s)
  unless the manifest declares `always`. Ticks run on the engine's own clock (`observability/identity.paced`), so they
  never count as a person and never keep an idle engine from stopping (`nucleo/idle_stop.py`).
- **The rule for any new periodic work.** Anything that runs on a timer for nobody must run inside `paced`, and so must
  every store write it causes. Otherwise its `widget/data` event is read as activity, and the engine never sleeps.

## The table

| Connector / widget | In: mechanism and delay | Suspended → wake | Out: write path | Maximum the platform offers | Gap |
|---|---|---|---|---|---|
| **WhatsApp** (`connectors/whatsapp`, vendored bridge) | **Push into the bridge** (Baileys live socket, `bridge/bridge.js` `messages.upsert`, `chats.update`). The engine polls the local bridge every `WA_POLL_INTERVAL` (5 s, `config.py`). Delay: ≤ 5 s to the bus, then ≤ 2 s to the store, the open card and the event pump. | The linked device reconnects and WhatsApp delivers what is pending. The relaunched bridge keeps its session on disk. | A send or reply queued in the store is flushed on the owner's beat, and the connector's nap wakes at once (`ingest.nap`). Confirmed by the bridge's echo (`connector.msg_out`). A send that failed on the link is held and retried once on the next reconnect (`outbound.retry_held`). A failed mark-read is re-published. | A linked device sees everything the phone syncs to it. There is no server-side chat list to page: the bridge's own book is the list. | Fixed here: the list now follows the platform with nobody reading (see below). Remaining: own messages in groups are not forwarded to the conversation, so only the list row moves. |
| **Telegram** (`connectors/telegram`, Telethon user client) | **Push** (MTProto updates over the client's connection: `NewMessage` in and out, `MessageRead`). The connector batches every `TG_BATCH_INTERVAL` (5 s). Delay: ≤ 5 s + 2 s. | `catch_up=True` (`service/__init__.py`). On reconnect Telethon asks `updates.getDifference` for what was missed. The server keeps a bounded number of events per box and answers «too long» past it. | Same queue → beat → nap wake path. A failure is said (`msg.send_failed`), never requeued. | The same push. The gap recovery is bounded by the server's event retention, not by a date. | The list follows the platform with nobody reading (fixed here). With nobody reading: one `GetDialogs` call per `background_idle_every_s` (300 s) while connected, one per `BEAT_AFTER_ERROR_S` (1800 s) after an answer that carried an error (a flood wait). A read of the card asks after `REFRESH_S` (60 s). |
| **Email** (`connectors/email`, IMAP + SMTP) | **Poll**: every `EMAIL_POLL_INTERVAL` (20 s, `config.py`), by UID cursor (`cursor.py`). Read and unread flags are polled too (`_poll_external_flags`). Delay: ≤ 20 s + 2 s. Raises `mail.in`. | The cursor survives, and the next poll brings everything after it. | Sends, replies, archive and trash are served the moment they arrive, beside the poll (`_serve_demands`). SMTP answers synchronously. | **IMAP IDLE** pushes new mail on a held connection (RFC 2177). Gmail's own push is `users.watch` → a Cloud Pub/Sub topic, renewed at least every 7 days. | IDLE is not used. No connection is held open by design (`membership.py`, `mailbox/__init__.py`). IDLE would bring 20 s down to about 1 s, at the cost of one held IMAP connection per mailbox. |
| **Messaging chat list** (`widgets/mensajeria/chatlist.py`) | A message that reaches triage joins its thread at once and moves its row (`_rows`). **New:** the owner's beat asks every connected platform for its first page with nobody reading (`owner._follow_lists`): at most once per `background_idle_every_s` (300 s, the idle period of every passive widget), and once per `BEAT_AFTER_ERROR_S` (1800 s) after an answer that carried an error (`chatlist._window_s`). The same window applies to WhatsApp, whose list is the local bridge's book. The answer moves rows and unread counters, and retires items read elsewhere (`store/sync._follow_unread`). Reading the card asks too, after `REFRESH_S` (60 s) (`chatlist.refresh`). | `answered_at` is wall-clock time, so the first beat after a wake asks again. | — | — | Before this change the list moved only when the card was read. A chat whose messages never reach triage (one he wrote in from his phone, a muted channel) kept rows days old. |
| **Google Calendar** (`connectors/calendar`, `widgets/agenda/gcal.py`) | **Poll, incremental**: each `tick` reads `events.list` with the stored `syncToken` per selected calendar (`service.fetch`). A quiet calendar costs one empty answer. The agenda declares `every: 10s`. Delay: ≤ 10 s with a screen open, ≤ 300 s with none. A screen that opens is synced within one period. A 410 falls back to a full window (−120 / +400 days). A new outside event gets the engine's own spoken notice (`_schedule_reminder`). There is no typed calendar event on the bus. **New:** a refused read (quota, 403, 5xx, every selected calendar refused) holds the next read for a wait that doubles from `RETRY_FLOOR_S` (60 s) to `RETRY_CEIL_S` (3600 s), or for the `Retry-After` Google named when longer. A good read clears it, and so does a reconnect (`on_calendar_connected`). A failure with no answer from Google (no network) is tried again after a fixed `RETRY_NO_ANSWER_S` (30 s) and does not lengthen the wait. A named wait is capped at the ceiling. While the read waits, the rows Google owes are still offered on their own wait. The hold is process memory (`gcal._READ`). | The tokens survive in the store. The first tick after a wake pulls the difference. | **Create:** sent at once before the local row is stored, and confirmed (`commit_meeting` → `status.mirrored`). A refusal marks the row `mirrorPending`, and each sync pass offers it again (`repush`). **Edit / move:** sent at once (`mirror.patch_google`). **New:** a refusal or a dropped connection marks the row `patchPending`, and the next sync pass offers it again until Google takes it. A row Google refuses again, create or edit, waits its next try on the row (`retryAt`, doubling from 60 s to 3600 s, cleared when Google takes it). A 404 / 410 on an edit settles the row: the next pull brings the deletion. The answer to an edit or a move Google did not take says so, the same way the create does (`patch_google(status)` → `mirror_offer`). The wait (`retryAt`, `retryGap`) is bookkeeping, never shown to the model. If the event changed in Google in the meantime, that pass brings it and the outside change wins. **Delete:** reports False when Google did not delete it (`delete_google`). | **Push**: `events.watch` / `calendarList.watch` POST a bodiless ping (headers only) to an HTTPS callback with a valid certificate. The client then does the same incremental sync. Channels expire and are recreated with a new id before expiry. Delivery is not guaranteed, so a poll stays as the safety net. | Push needs a public HTTPS address the engine owns, and a renewal job. Without them the bound is the tick: 10 s while looking, 300 s otherwise. |
| **Google Contacts** (`connectors/contacts`, `widgets/contactos`) | **Poll, incremental**: the People API with a sync token (`gcontacts.py`). Ticks every 30 s and reads Google at most every `PERIOD` (60 s); 300 s with no screen open. The messaging address books follow message events, at most every 60 s, with a 900 s safety net (`sources.py`). | Sync token kept; a 410 is handled (`google_people.py`). | Only with `sync.out` on and the write tier granted, on the next pass (push before pull), with an etag. | **No push exists** for contacts: sync tokens only. | Two suspected defects (unverified): a failed row is stamped as pushed, and a failed delete is cleared (`gcontacts.py` `_mark_pushed`, `pendingDeletes`). |
| **Drive / OneDrive** (`connectors/files`, `widgets/archivos`) | **On demand**: the card refreshes a listing older than `FRESH_S` (120 s). | Nothing runs. | Read only (no upload, rename or delete in the cloud). | Drive `changes.watch` (push, same channel rules as Calendar) or a `changes.list` page token. | Nothing to follow while nobody looks; acceptable for a browser of files. |
| **Google Photos** (`connectors/photos`) | **On demand** through the Picker API. While a pick is pending, polled every 20 s (300 s with no screen). | The pending session is retried. | Read only. | The Picker API has no library read and no push. | None within the API. |
| **YouTube account** (`connectors/video`, `widgets/youtube`) | **On demand**: subscriptions' uploads are read only when asked (V2-597). A followed channel's page and RSS feed are re-read when that channel is opened (`channels.py`). | Nothing runs. | Read only (`youtube.readonly`). | **PubSubHubbub** per channel (hub `pubsubhubbub.appspot.com`, topic `…/feeds/videos.xml?channel_id=…`) POSTs to a reachable callback. Or poll the channel's public RSS feed: no key, no quota. | No «tell me when X uploads». Design below. |
| **Music / Spotify** (`connectors/spotify`, `widgets/musica`) | **Poll**: now-playing every 5 s with a screen open, 300 s otherwise; skipped when our own player plays. | Nothing to catch up (it is the present). | Player commands are immediate, retried once on 401 and once on «no active device», and confirmed by re-reading playback. | Spotify's Web API has no push. | None. |
| **MeshKore clusters** (`connectors/meshkore`) | **Push**: one WebSocket per cluster, reconnect backoff 1–30 s. Raises `cluster.msg`. | The server keeps no history; what arrives while disconnected is lost by design. | Sent at once through the gates; `delivered=0` = the peer is offline; no retry. | Store-and-forward would need a server-side mailbox (`zaelar-meshkore-network.md`). | Offline delivery is a server feature, not a connector one. |
| **Architect, torrent, markets, search, map** | Polled only while a task or a download is in flight, or read on demand. | — | — | — | Not outside sync in the sense of this page. |

## What changed with this page (2026-11-26)

- **4.643, the chat lists follow the platforms with nobody reading.** Until now the list moved only when the card was
  read. The messaging owner's beat now asks each connected platform for its first page every `REFRESH_S`. The ask and
  its answer are written inside `paced`, so a list refreshed every minute never keeps an idle engine awake
  (`chatlist.paced_answer`).
- **4.644, an edit Google did not take is owed.** `mirror.patch_google` now returns whether Google took the edit, and
  marks the row `patchPending` when it did not. `repush` offers it again on each sync pass, next to the creates Google
  refused (`mirrorPending`).
- **Every timed outside call has a bound.** A row Google refuses again and a refused calendar read wait a next try that
  doubles from 60 s to an hour, honour `Retry-After`, and clear on success (`agenda/mirror.due` / `hold` / `settle`).
  A 404 / 410 on an edit settles the row. No answer at all (no network) is a 30 s retry, not a refusal; a reconnect clears
  the read's wait; the rows are offered while the read waits; an edit Google did not take is said. A Google Calendar refusal now carries its `status` and `retry_after`
  (`google_calendar._refused`), and a read where every selected calendar was refused is a refusal. The chat list's beat
  asks once an idle period (300 s), and once per 1800 s after an answer with an error. A read of the card keeps 60 s.

## Open designs (not built)

- **Calendar push.** Call `events.watch` on each selected calendar with the engine's public HTTPS callback. On each
  ping, enqueue the agenda's tick for that widget only; the incremental sync already does the rest. A daily job
  recreates channels close to expiry. The 10 s / 300 s tick stays as the safety net, because delivery is not
  guaranteed. This needs an address reachable from the internet, so it is a deployment choice. The seam: if
  `CALENDAR_PUSH_URL` is set, watch.
- **A typed calendar event.** A row created or moved from outside could raise an engine event the way a message
  raises `connector.msg`, so that an errand waiting on «when she accepts» wakes up. That is a new event type in
  `nucleo/events/vocabulary.py`, which is a core change. The pull itself is already there.
- **IMAP IDLE.** One held connection per mailbox, re-issued every 29 minutes (RFC 2177), with the poll kept as a
  fallback. The trade-off is one more socket per account against about 20 s of delay.
- **«Tell me when channel X uploads».** The cheapest route that needs no new piece: let `youtube` declare
  `"background": {"every": "15m"}`, and have its tick read the public RSS feed of each followed channel (already
  fetched by `channel_fetch`). Compare that with the last video id it saw. A new id becomes a row on the card.
  Raising it to the agent needs an engine event type, which is the same core change as the calendar event above.
  PubSubHubbub would replace the poll with a push, but needs the same public callback as Calendar push.
