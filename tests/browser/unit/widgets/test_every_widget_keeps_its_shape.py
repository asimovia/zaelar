"""Every shipped widget keeps its shape, and none grows back (refactor2710-12 T-05).

The shape: no Python file over 400 lines, no client module (`widget.js` or `js/*.js`) over 600 — a file over that
splits into a folder of concerns (`data.py` stays the contract, `js/` holds the client's parts). The files that were
over before this pass and are owned by a later one are listed with the size they had: they may only shrink. And each
widget's total, Python and client, may only shrink from what was measured when the shape landed (2026-10-28).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[4]
WIDGETS = ENGINE / "widgets"
PY_MAX, JS_MAX = 400, 600

#: Over the shape today, owned by a later pass. Empty since refactor2710-99 split the last nine; only shrink.
GRANDFATHERED: dict[str, int] = {}
#: widget → (Python lines, client lines), measured 2026-10-28; results lowered by V2-831 R9 and R9b (tightening paid
#: for the door flattener and its labels). Lower it when a widget shrinks; never raise it.
# 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet, the source can be named — `on_unmet`, `here`, outbox, writes log, set_seq/rev/fetched_at): agenda +196/+0, archivos +54/+0, contactos +25/+0, documento +19/+0, fotos +60/+0, imagenes +6/+0, map +34/+0, markets +13/+0, mensajeria +123/+0, musica +20/+0, results +35/+0 (mensajeria +3 Python is another session's, measured on main).
CEILINGS = {
    "results": (3314, 1629),  # +63 py 2026-11-22 re-measured: what the kept code reached in nucleo/turn MOVED here (146d62f9c, old turn L1 B2), landed with no ceiling; +84 py 2026-11-21 INI-078 F2 step 8 T3: a question asked on a row of the sheet MOVED here from the old turn (`row_ask.py`); results +15 py 2026-11-17 demo sandbox S2 (4.220): a layout named by a declared alias is that layout for the act and its end state (`spec_call.py`); results +2 js 2026-11-13 V2-884 step-3 audit P2-2 (4.507): the record PAINTED is reported (`findFocused`); results +9 js 2026-11-13 V2-884 step 3 (4.507): the sheet says its tab and open record after every paint; results +4 py/+0 js 2026-11-13 V2-877 #10 (4.500): an app's answers read the UI pack through one door (`widgets/say.py`) instead of Spanish literals — youtube, navegador, results, musica, agenda, contactos, producers; +13 py 2026-11-11 V2-879 O3: the listing pass reports the rows the sheet kept (`results.holding`); +25 py / +43 js 2026-11-11 V2-877 #9 (4.466): the sheet paints only what he reads and fits the hand; +100 py / −2 js 2026-11-09 V2-868 D4 (4.416): a worker's row says where it was found or lands in Rejected (`results/provenance.py`, the screen at the sheet's one door); # +4 2026-11-08 V2-861 (5.73): `choose` takes a row's number or words through `detail`'s finder, the refusal shared (`find.no_row`); +2 V2-840 H5 (12.840): a criteria change on a finished errand's sheet is handed to the circuit (`nucleo/circuit/reopen.py`); +301 V2-840 H4 (7.87): every row brings its picture — page cover backfill + local copy, in the background, the gap counted at the door (`results/media.py`); +3 V2-837×V2-838 merge (the door event and the rule read meet in one module); +53 V2-838 (12.838): the door reads his standing exclusions, names the rule, rechecks every sheet when one is written; +86 V2-837 G10 (7.86): one door event per push with its counts (`results/door_event.py`); +68 V2-835 T1/T2 (12.835, 12.837): a declared exclusion at the door, and the pool a present narrows from (results/pool.py); +13 V2-831 audit A7 (4.331): a fact keeps its key, labelled from the pack on every read; +8 audit A8 (4.322): a row with a link or picture of its own is kept (modularity §8)
    "agenda": (6284, 1950),  # +7 py 2026-11-28 (V2-953 §#3, 2.1893): his asked notice is a popup on Google and comes off when unasked (`mirror._our_popup`), a day of notices owed to the sync pass; +18 py 2026-11-28 (V2-953, 4.707): a list's question names the rows that go (`confirm.confirm_values`), a day's sweep leaves its trash entry; +17 py 2026-11-28 (#401, 4.705): a list emptied or deleted by its name or number owes a READ end state — `spec_call._the_list` resolves it by `pick_list`; +4 py 2026-11-28 (#396, 4.703): the same notice asked again is that notice — one job per thing and instant (`notice.py`); +6 py 2026-11-27 (V2-950 B1): the task refusal out of `tasklists.apply` (`_which`); +7 py 2026-11-27 (V2-950 B3, B4): `add_reminder` names its entry and returns its id, a loose notice reads its pack line (`notice`); +2 py 2026-11-27 (V2-950 B1, 4.662): a task edit that finds no row asks which (`tasklists`); +13 py 2026-11-27 (V2-950 T3, 4.662): an edit that finds no row asks which, with that day's rows (`edit.not_found`); +29 py 2026-11-26 (V2-950 F, 4.645–4.647): one shape for «what» and «when» (each writer's `text_field`, `series.normalize` reading `when`), a hint on every action, a named list counts its rows; +91 py 2026-11-26 (4.644): a row or the read Google refused waits a next try that doubles to an hour (`mirror.due`/`hold`/`settle`), a 404/410 on an edit settles it, the writes go on while the read waits, and an edit Google did not take is said (`patch_google(status)` → `mirror_offer`); +26 py 2026-11-26 (4.644): an edit Google did not take is owed (`patchPending`) and offered again by the sync pass, its mirror moved to `mirror.py`; +29 py 2026-11-26 (plan estado-UI X8): an event moved in Google moves its notice (`reminders.move_with`); +14 py 2026-11-26 (plan estado-UI N1): the face its order last pushed, for the line with no screen (`facts`); agenda +21 py 2026-11-24 (4.624): an act's own fields lead its answer (`data.answer`) and every task act reads its list back from the saved store (`tasklists.read_back`); agenda +2 py/+4 js 2026-11-22 (screen-scoped tools): its ‹ › / Hoy / view tabs are `show_day` (with `anchor`), the section switch `show_tasks`; agenda +51 py 2026-11-17 E-04 audit (4.558): a notice's day and hour slots are read strictly and the door asks in its own words (`notice.instant_of`, `_hour_of`, `when._read_date`); agenda +56 py/+4 js 2026-11-16 E-04 (4.557-4.559, landed without this ceiling): a list is born with its rows (`tasklists._add_list`), a standalone notice reads the card's day and hour, a list's name keeps its line on a phone; agenda +12 js 2026-11-13 V2-884 step 3 (4.505): the card says its face and date after every paint; agenda +24 py/+0 js 2026-11-13 V2-880 (4.400): a row Google refused while connected is offered again on each sync pass (`gcal._push`/`repush`); +2 of the total: flash's fallback lines read the base pack (3.187); agenda +1 py/+0 js 2026-11-13 V2-877 #10 (4.500): an app's answers read the UI pack through one door (`widgets/say.py`) instead of Spanish literals — youtube, navegador, results, musica, agenda, contactos, producers; −13 js 2026-11-13 V2-882: the band is the house bar (its 1040/820 tiers gone); +70 py 2026-11-12 E0 (3.205): twin notices ring once — one job per (words, instant) (`reminders._twin`), kept while any row still carries it (`_shared`, read from the rows the caller holds), the sweep passing its rows; an unreadable queue or store is said; +157 py 2026-11-12 (2.1725, 2.1727): two appointments of one title on one day are two rows (`currentTime` narrowing in `when.by_current_time`, the «which?» refusal, `no_change`, where a moved row was) and a correction onto the other row is one unit (`edit.undo_of` put-back guard, `edit.correction_owed`); `by_current_time` moved from `sweep.py` to `when.py` to keep `sweep.py` under 400; +33 py 2026-11-11 V2-886 0c/fila 5/6: a named weekday that is the current day is that day, an end state rendered over what the card stores (`spec_call`), the player report; +61 js 2026-11-11 V2-876 P-30…P-32 (4.462): the phone card — one control row, wrapping titles, the opening hour, `fmtWhen`, the bell as a target; +42 py 2026-11-10 V2-872 F2 (2.843): a series notice hands over to the next occurrence right after it rings and at start (`reminders.py`), so an engine woken for one notice never sleeps through the next; +53 2026-11-06 (4.392): an appointment's notice follows its row — the Google tick fetches without the lock and merges under it (`service.fetch`/`merge`), the asked notice rings on the row written (`_row`), the tick sweeps notices no row carries (`reminders.drop_orphans`); +14/−1 V2-834 T36 (S1 audit H7): a meeting is answered as seen — the row minus its declared bookkeeping (`details.as_seen`), one function for open_meeting and show_day instead of two hand-picked subsets; +12/+3 V2-831 T-19 pass 9 Z1 (4.334): their answer needs a source (modularity §8); refactor2710-06 T-06: the notice bounds MOVED in (agenda/notice.py), flash −1 755
    # +21 archivos / +15 fotos 2026-11-08 V2-861 (5.73): the explorer numbers its rows and opens one by number or name
    # (`_named_entry`), the gallery numbers what a search found.
    "archivos": (1140, 1143), "clock": (19, 82), "contactos": (4336, 1635),  # +39 py 2026-11-19 (3.242, dd78284e9 +37 / 7e68999e1 +2): the reference index is built once per version of the store (`digest._index_key`, `_REFS`), ranked by identity, not compared whole rows n²; +201 py 2026-11-18 V2-934 (4.592): the look back joins what only a full name joins, members and number-named accounts kept out of sight and surfaced by themselves, every carrier of a shared name named, a two-word name read by sound for the turn; +20 py 2026-11-18 V2-936 (4.588): a message from nobody's row marks its source owed a read (`sources.nudge`); +277 py 2026-11-18 V2-934 (4.586): a said name ranked with its confidence (`who.py`), a linked source read by itself with the names its conversations carried (`sources.py`), one address book's two entries of a person (`identity.akin`); +14 py 2026-11-18 V2-934 (4.583): `data.on_start` — the look back run and written at the engine's start; contactos +595 py/+5 js 2026-11-18 V2-934 (4.581): one person is one row whatever the source — `identity.py` (what proves a person, the look back), `fusion.py` (the fold, its undo, the id that keeps answering), `person_actions.py` (his word: merge and split), the names other sources give shown on the card; contactos +15 py/+3 js 2026-11-14 V2-866 (fa176d131, 15c3c2bee): the card's contact messages and A2A badge, and the A2A actions log what they caught; contactos +70 py 2026-11-14 V2-866 F3 (6.13): the card's A2A buttons and the contact.saved publish (`contactos/a2a_actions.py`); archivos +3 js 2026-11-13 V2-884 step-5 audit P2-3 (4.519): the files card says its search and the storage whose chip is lit; archivos +11 js 2026-11-13 V2-884 C8 step 5 (4.519): the files card says its section, its folder and the file in its viewer (`reportShown`); contactos +10 js 2026-11-13 V2-884 step 3 (4.506): the card says whose card is open; contactos +1 py/+0 js 2026-11-13 V2-877 #10 (4.500): an app's answers read the UI pack through one door (`widgets/say.py`) instead of Spanish literals — youtube, navegador, results, musica, agenda, contactos, producers; contactos +3 py/+0 js 2026-11-13 V2-880 (4.402): his contacts sync stamps `sync.lastManual`, its end state (the hourly pass moves `last` too); contactos −2 js 2026-11-13 V2-882: the house bar; +14 py 2026-11-12 E0 (3.204): a merge in the widget thread gives the loop its turn between batches (`imports.give_way`, `GIVE_WAY_EVERY`; both merges and `gmerge`); V2-887 step 9: +18 py (a sync pass says it is running), −7 js (status icons, not buttons); +4 V2-857 phase 2: a person is a rule's subject (`digest.people_named`); +142/+308 V2-854 F5 (4.390, 4.391): the card shows his groups (rail, strip, selection), aliases, relation and agents (`js/people.js`), a relation files a person in its native group, the WhatsApp mirror derived, a message to a group handed to the conversation (`message_group`); +378 V2-854 F1 (2.1500): his groups as rows with an id (`groups.py`, `group_actions.py`), linked agents, the derived unclassified, where a word came from; +10 V2-850 (4.358): people_named carries what his chats call a person; +3 V2-850 (4.358): the record names its chat name; +20 V2-850 (2.1010): «which Raquel?» answered with the closest three; +33 V2-849 (4.356): the digest, people_named and ref_index closest first; +54 V2-849 (4.355): aliases and relation — `set_alias`, the declared `relations`, schema v3
   
    # map +15 py / +66 js, markets +27 js 2026-11-11 V2-877 #8 (4.465): the base map always drawn (his area or the world), corner zoom and one-finger pan; the markets empty page with its field and the phone sizes
    "documento": (508, 400), "fotos": (317, 288), "imagenes": (398, 248), "map": (524, 241),  # +11 py 2026-11-26 (plan estado-UI N1): the picture its order puts in front (`facts`); +9 py 2026-11-26 (plan estado-UI N1): the document and the marked passage its order holds (`facts`); +2 js 2026-11-26 (plan estado-UI V6): a map with no size forgets its zoom; +3 js 2026-11-26 (plan estado-UI V4): the gallery says what it holds once mounted; +2 js 2026-11-26 (plan estado-UI V3): a sheet with no layout forgets its passage; documento +22 py 2026-11-13 demo sandbox b138 F2 (4.533): a stem counts where a word begins, a hyphen between letters is a space, the goto names the passage it landed on (`blocks.lead`) and says when it finds none; map +25 py 2026-11-13 demo b137 W1 (3.230): a place named as he began it is his; documento +1 js 2026-11-13 V2-884 step-5 audit P3 (4.517): headings measured from the page itself, the goto mark wins only on the paint that drew it; documento +1 js 2026-11-13 V2-884 step-5 audit P1-1/P2-1: a paint invalidates what the previous one armed (fotos observer and timer on the root, documento's scroll timer) and the reporter drops a report said for data the screen no longer shows (`{of: data}`); fotos +3 js 2026-11-13 V2-884 step-5 audit P1-1/P2-1: a paint invalidates what the previous one armed (fotos observer and timer on the root, documento's scroll timer) and the reporter drops a report said for data the screen no longer shows (`{of: data}`); documento +4 py 2026-11-13 (4.521): a number in the passage he names is its identity (`_best_block`); fotos +22 js 2026-11-13 V2-884 C8 step 5 (4.518): the gallery says its filter, its count and the year his scroll shows (`reporter`, an applied report owed until sent); documento +25 js 2026-11-13 V2-884 C8 step 5 (4.517): the document card says its document and the passage he reads, on paint and on his scroll (`reportShown`); imagenes +9 js 2026-11-13 V2-884 C8 step 5 (4.516): the image viewer says its picture and its slideshow (`reportShown`); map +11 js 2026-11-13 V2-884 C8 step 5 (4.514): the map says its pins, its pick and his zoom (`reportShown`); fotos +1 js 2026-11-13 V2-882 (4.497): its toolbar is a house bar (lead · tray, the toolbar import); map +199 py 2026-11-11 V2-879 O1 (8350f7d3b, restored 27b873242): the map's places come from the sheet's rows or his words, its show declares what it fills; documento +47 V2-862 (4.413): a report is KEPT at its end (library file + the task copy) and restored by the reopen door; imagenes +18 V2-834 T37 (S1 audit H8): the picture in front is in its digest
    "markets": (247, 180),  # markets +1 js 2026-11-13 V2-884 step-5 audit P3 (4.515): the period said from the server's own list, at rest on the default; markets +11 js 2026-11-13 V2-884 C8 step 5 (4.515): the markets card says its quote and period (`reportShown`); +6 py 2026-11-10 V2-873 (4.218): a `range` that names no period is refused with its field
    "mensajeria": (5458, 3280),  # +268 py/+350 js (the draft moves with the route: `open._carry_draft`, `composer.carry`) 2026-11-28 (V2-955 M3, 4.711/4.712; the mail client still lives in this card and leaves with M2, which lowers it): the ONE inbox — every chat platform folded by person (`views/inbox.py`), its drafts and failed sends, «this chat» for readchat/hide — and its client by pane: the band, the rows keyed by conversation, the conversation with keyed bubbles and its menus, the composer pill with the route chip (`js/inbox.js`, `conv.js`, `composer.js`, `glyph.js`, `look.js`), the profiles and the old chat lists retired (−); −974 py 2026-11-28 (V2-955 M2a-2): the send machinery (outbound/, held) moved to `widgets/messages/`, the forward's mailbox files kept here (`forward_files.py`), the owner's writes behind the store's door; −156 py 2026-11-28 (V2-955 M2a-2): the one store's shape moved to `widgets/messages/shape.py` (−107) and the M2a bridge files gone (−49); −825 py 2026-11-28 (V2-955 M2a): drafts, sent, thread, names, policy and media moved to the shared `widgets/messages/` (885 lines, measured by its own test there), each old path a 7-line bridge until the restart; +13 py 2026-11-28 (V2-953, 4.706): a scheduled send is a row of his «Scheduled» list and its cancel ends its outbox row (`held.board_rows`, `held.cancel`); +54 py/−19 js 2026-11-28 (V2-950 P5b #391, 2.1888): a trash and a reply name their item in the question and a trash is bound to its mail id for his yes (`fetch.asked_mail`/`bound_mail`/`chat_of`, `send.bound`); +7 py 2026-11-27 (V2-950 S0, pass 12): a time the send cannot read is refused before asking (`would_refuse`) and the card's own Send keeps the time (`card_send.send(not_before)`); +56 py 2026-11-27 (V2-950 S0, 4.700): `send_to` leaves later by `at`/`in_minutes` and its question says when (`held.said_when`, `confirm_values`), and a send whose words name two people is refused naming both (`outbound/several.py`); +15 py 2026-11-26 (4.643): the chat list's beat asks once an idle period, longer after an error (`chatlist._window_s`); +51 py 2026-11-26 (4.643): the chat lists follow the platforms on the owner's beat, ask and answer on the engine's own clock; mensajeria +49 py 2026-11-26 (4.635): a held draft is dropped by ONE offered act read back from its `held` rows, and `cancel_send` over a draft is refused before the queue; mensajeria +33 py 2026-11-26 (4.634): the card follows the platforms (chat-list refresh on read, inbox by last activity, unread reconcile); mensajeria +15 py 2026-11-26 (2.137): a read waits a bounded time for the real mailbox (`_fill_within`); +14 py 2026-11-26 (plan estado-UI N1): the conversation, face, tab and folder its order holds (`facts`); +53 py 2026-11-25 (operator: a message that left twice could not be taken back): `unsend` deletes for everyone a message WE sent (the message found by the card, an order to its connector, its outbox row as receipt), and the queue never takes the same message twice (`outbound.queue._same`); before: +58 js 2026-11-22 (operator): the chat list opens on the house tabs band (Todos · No leídos · Personas · Grupos · Canales, the same `show_view {kind}`), a criterion is a chip with ✕ over that SAME list instead of a screen that hid it, and each row is avatar · name · time / last message · unread badge (`js/chats.js`); +20 py 2026-11-22 (titular name): every reader that names a sender or a chat to him or to the model asks `chat_names` (inbox read, chat list, peek, answers, fetch, held drafts, the chat in front); +52 py/+11 js 2026-11-22 (screen-scoped tools): the chat list's kind filter is `show_view {kind}` — one reading for the answer and the act (`chatlist.kind_of`/`of_kind`, `open.view_of`), kept by the pushed view (`_push_view`), the chips call it, and the card reports its `screen` and `kind`; +18 js 2026-11-22 (operator): a held draft lives in its conversation — «Borrador: …» in its chat row, a row of the list for a person with no chat, never a banner (`js/chats.js` draftsByChat/draftRows); +238 py/+123 js 2026-11-22 (re-measured at merge): the GROUP screen — one platform-agnostic group model (`groups.py`: members, messages, files, its tab) and its tabs Chat · Members · Files (`js/group.js`, one view with a WhatsApp and a Telegram entry), `open {tab}`, the card's read names the chats of his real list (`chatlist.answer`); +21 py 2026-11-21 C2 A3: the card's veto answers his held Send at once, a held draft's send settles its order; +1 py 2026-11-21 C2 A2: a draft's write answers the text it replaced; +1 js 2026-11-21 C2 A3: the mail draft screen's Send carries its ref; +162 py 2026-11-19 (5.77, 2.1801, V2-938): every order names its lane and leaves through the exit door (1776debb9 +98, `outbound/lane.py`), each messaging act has the message's owner (cd1a97dab +22), a group name read by its sound (557e1a35f +21), one send owner (d44a9272c +10), a go-ahead answers only its confirmation (6acb9baa4 +7), the rest ±4; +1 py 2026-11-18: re-measured over what landed; +201 py 2026-11-18 V2-935 (4.590): leaving a group is a declared act — resolved among his groups, one outbox row settled when every chat is gone, the owner applies the connectors' echo (`actions/leave.py`); +102 py 2026-11-18 V2-936 (4.588): media leaves oldest first over its disk budget (`media._over_budget`), a search that names a conversation asks its platform for it (`views/deeper.py`); +59 py 2026-11-18 V2-934 (4.582): the conversation he has open is the first reading of a name it carries (`outbound/in_front.py`); +4 py 2026-11-18 V2-931 (2.1809): a group born with a first message is a send, a bare one its own declared class (`consent_scope`); +4 py 2026-11-17 V2-931 (2.1803): a draft opens her conversation with the text in its box; +4 py 2026-11-16 V2-919 audit 4 (2.1784): an outbox row names its class (`kind`) when its order is not a message to a person; +9 py 2026-11-16 V2-919 M3 (2.1784): the group order opens its outbox receipt and the connector's chat row carrying the order's ref settles it — the order's end state; +18 py 2026-11-15 V2-909 (4.408): once every link reported and none is up a send is refused channel_down and nothing is queued; +11 py 2026-11-13 demo b136 E2 (4.531): one resolver for the mail veto and open, held = holding that message id; mensajeria +11 js 2026-11-13 V2-884 step 3 (4.508): the card says which conversation is open; mensajeria +18 py/+0 js 2026-11-13 V2-880 (5.76): the messages card's answers read the UI pack through one door (`mensajeria/words.py`) instead of Spanish literals; +1 js 2026-11-13 V2-876 T5 (4.499): the header is a house bar (the toolbar import); +4 js 2026-11-13 V2-882 (4.497): the chat list and criterion toolbars are house bars (the import, the lead/tray wiring, the menu step's chip row); +10 py 2026-11-10 V2-872 F2 (2.842): the durable `taken` ledger is asked BEFORE the classifier (`owner/apply.py`), so a re-delivered message never reaches the model twice; +10 py 2026-11-09 #208 (V2-850): a refused send closes its check, a who-question leaves the open conversation; +5 V2-857 phase 6: each automatic reply is read by the one act door with the person it goes to (`directory.subject_of`, shared with the errand mandate); +100 V2-852/857: an act's dry refusal is readable before any question (`would_refuse`, `draft_named`) and the autoresponder yields to the message's owner (`_owned_elsewhere`); +19 V2-851 F5b (2.1211): a send that names nobody is an ASK_FACT at the door, and the card declares the missing fact (`needs_of`) so a gate asks the fact, not his consent; +1 V2-850 (2.1010): the which-question carries its names (`say_args`);  # +83 V2-847/V2-849 (2.1009, 4.354, 4.355): who a reply to a number reaches (`recipients_of`, `reply_target`), a feed dropped from an older store, the «which one?» question closest first with what tells them apart, his answer kept
    "musica": (1981, 2903),  # +11 py 2026-11-26 (V2-950 L2, 4.645): a playlist is deleted by what goes — the list and its songs (`data.radius`), so an empty one runs and a full one asks; +3 py +94 js 2026-11-26 (4.640-4.642): a transport tap seen at once, sent once, its last intent wins and a failure said on the card (`controls.tapTransport`); an older revision dropped and a replacing song coalesced over a burst (`widget.isStale`/`syncPlayerOnce`); a loading player never read as a silenced one and a moving clock is playing (`players` message handler); a row number under its obvious names (`browse.a_play_result`); +3 py +30 js 2026-11-26 (4.470): the phone's mini-player at the card's foot while something sounds (`controls.miniBar`), and a found row picked by its number, uri, name or owner; +4 py +47 js 2026-11-26 (4.470): the search shows what was found NUMBERED, the same rows the agent reads and `play_result` picks from (`foundPanel`), and a picked song plays by its title and its artist with the songs found after it as its queue; +3 py 2026-11-26 (plan estado-UI X1, the review): another person's Spotify is never kept; +28 py 2026-11-26 (plan estado-UI X1): Spotify read while someone looks (`now_playing.tick`) and the line from that reading (`sound.facts`); +1 py 2026-11-26 (plan estado-UI N1): the facts say what was ordered to sound (`playing`); +3 js 2026-11-25 (plan estado-UI S4): the card reports the title its player bar shows; +14 js 2026-11-24 voz-a-tope V6.1 (4.621): the sound unlock listens on the card, and «playing» is the page player's word (`heard`); +4 js 2026-11-22 (screen-scoped tools): the card reports the face it drew (`reportScreen`); +3 js 2026-11-16 E-04 (landed without this ceiling): the kept end of a long title starts at a word (`views.tailStart`); +8 py 2026-11-13 demo b136 U2 (4.532): the refusal walk bounded per order, then said with the site as fallback; +10 py 2026-11-13 V2-884 players audit P1: the music state line is painted only while the page plays (`surface_acts`, one rule with the card's mode) — beside Spotify on his device it said «!playing» or «unreported»; −24 py/+13 js 2026-11-13 V2-884 step 2 (4.297, 4.440): the music card's page players (the hidden embed and the <audio>) say what they do through the state door with the protocol every card's player shares (`/frontend/app/lib/player-report.js`), and the «tap for sound» row follows the engine's fact (`player_audio` and the stored flag retired); musica +1 py/+0 js 2026-11-13 V2-877 #10 (4.500): a missing local file is refused in his language; musica +1 py/+0 js 2026-11-13 V2-877 #10 (4.500): an app's answers read the UI pack through one door (`widgets/say.py`) instead of Spanish literals — youtube, navegador, results, musica, agenda, contactos, producers; +3 py 2026-11-11 V2-886 fila 6: the state the brain reads is the player's report; +47/+14 2026-11-10 V2-873 (4.440): «here» is written by the page player's report; the card reports its player's refusal (`player_error`, `_ytRefused`), the refused song is skipped and our pick moves on; +37/+27 2026-11-08 (5.74): the card shows only a session that is ours — blank when Spotify plays elsewhere and it was never ours, locked with take control / let it be when ours was taken (`now_playing._ours_taken`, `release`, `js takenBy`), and the bar always says where it sounds; +3 2026-11-08 (5.74): a refusal carries its provider and the device it names (`actions._a_playback`); +20/+40 2026-11-08 (5.74): Spotify sounding on another device of the account — the card is told where (`now_playing._elsewhere`), `take_over` is declared, and the strip asks twice before taking control (`js/browse.js`, its style); +123 2026-11-08 V2-861 (5.72): a request said to the agent opens the card blank on its search and keeps the numbered candidates with their owners (`browse.begin_search/after_play`), `play_result` picks one by number, name or owner, the digest names them; +22/+15 2026-11-08 V2-860 T2.4 (5.71): the card's search ranks through the media door and hands back what can be played, a tapped uri takes `music.play_whole`, the «Podcasts» shelf; +2/+810 4544306d9 (2026-11-02, notes.md «the responsive pass»): one app with a desktop face and a phone face — the arrangement read from the card's box (`js/layout.js`, `js/style_layout.js`), bottom nav, mini-player, the queue as drawer/sheet, a `collection` face; presentation only, every file inside its shape
    "navegador": (7036, 197),  # +208 py 2026-11-22 re-measured: what the kept code reached in nucleo/flash MOVED here (533858c7a, old turn L1 B3: `errand_sheet.py`), landed with no ceiling; +663 py 2026-11-21 INI-078 F2 step 8 T4: what the browser and its sheet put in front of a model MOVED here from the old turn (`live_lines`, `live_nav`, `live_sheet`); navegador +29 py 2026-11-16 V2-918 (4.550): a context on a browser reached over CDP (`owner_page._connect_remote`), the reconnect when it ended, the consent cookies as one constant and the context preparation shared by both paths (`_prepare_context`); navegador +17 py 2026-11-13 V2-884 step 4 (4.509): the page's site and title as host facts (`_host`, a strict `domain`), a task tab the app's own (`instance_exists`); navegador +3 py/+0 js 2026-11-13 V2-877 #10 (4.500): an app's answers read the UI pack through one door (`widgets/say.py`) instead of Spanish literals — youtube, navegador, results, musica, agenda, contactos, producers; navegador +0 py/+10 js 2026-11-13 V2-877 #10 (4.499): the browser card draws the main tab's own capture and, with none, says why (failed · ended without one · nothing open and the request that fills it) instead of «opening the tab…» forever; navegador +4 py/+0 js 2026-11-13 V2-880 (4.410): a failed navigation is an outcome — it moves `rev` and lands in `failed`, never in `error` (the reader's «cannot read this card»); +3 py 2026-11-11 V2-877 #10: a wait line is said in the session's language; +14 2026-11-09 V2-836 (#256): the browser launches through his tunnel's local forwarder while it is up (`navegador/owner_page.py` `_egress_args`); # +308 2026-11-09 V2-575 P3 (4.420): the relay transport to his daemon (`navegador/owner_login/relay_link.py`), the session import that survives a relaunch (`owner_page.py`) and the phone block (`authenticate.py`); # +25 2026-11-09 V2-868 D3 (2.1656): `awaiting_login`/`blocked` park the errand as a wait (`tasks/fields.py`, `auth_memory.py` answers it on a confirmed sign-in); # +186 V2-575 P2 (2026-11-09): the sign-in window on the local daemon — the loopback transport, the backend switch and the window's watcher (`navegador/owner_login/daemon_link.py`); +107 V2-837 G6 (7.85): every navigation's status, time, size and wall (`navegador/page_outcome.py`); +68 V2-835 T5 (4.351/4.352): a login wait ends with its task/tab/time, a fallen-back launch is labelled and blocked, the wall note informs instead of offering a sign-in
    "cycling": (2356, 1742),  # 2026-11-27 V2-901: the cycling widget joins main (ported from the previous product, every file under its shape)  # +258 py / +211 js 2026-11-27 V2-901: his bikes (`bikes.py`, `js/bikes.js`) — kind per ride, same-kind ghost and rankings; the ghost pane split out of ride.js
    "activity": (256, 357), "search": (153, 132), "timer": (146, 277), "youtube": (3783, 3038),  # youtube +32 py/+12 js 2026-11-28 (V2-953 #4, 4.702): «Para ti» keeps out the creator's own channels and another alphabet, a quiet channel still shows two of its uploads, an unknown name keeps the refresh pending, a video id is an id, «Borrar historial» on a second tap; youtube +308 py/+297 js 2026-11-28 (V2-952 #393, 4.702): the calm feed — one bounded refresh over the per-channel cache, related channels, the watched state (`home_feed.py`), Inicio/Para ti/Historial by day (`js/faces.js`, `js/watched.js`, `js/style_feed.js`), the channel strip a declared act (`filter_feed`); youtube +2 py 2026-11-26 (V2-950 L1): the most recent upload is the call's declared `order` field (`data._wants_latest`), passed to the search; youtube +15 py 2026-11-26 (V2-950 F1, 4.645): a saved list is deleted by what goes — the list and its videos (`library.radius`), so an empty one runs and a full one asks; timer +1 js 2026-11-26 (plan estado-UI V5): the face counts from the hour it ends; timer +11 py 2026-11-26 (plan estado-UI V1): the phase its order sets, by the clock (`facts`); youtube +2 py 2026-11-26 (plan estado-UI N1): the facts say what was ordered to play (`playing`); youtube +3 js 2026-11-24 voz-a-tope V6.1: the sound unlock listens on the card, never the page; youtube +30 py +55 js 2026-11-24 INI-042 #53 (4.621): the controls read the player, never the order, and an act answers the player's word; youtube +2 js 2026-11-22 (screen-scoped tools): `screen` reports a channel page open inside «subs»; archivos +2 js same day: the torrents tab and list/grid layout reported; timer +8 py 2026-11-22 (7ab4c4d83, 12ae6333a): a `set` with no time is refused and leaves his countdown as it was; a start with nothing left says `running: false`; youtube +1 py/+56 js 2026-11-17 (4.562 audit): a stored recent query capped, a seek drag held against the player's clock, his typed search carried across a rebuild, a ⋮ sheet closed when its rows change, labels re-read per paint; youtube +7 py/+457 js 2026-11-17 (4.562, the operator: its phone view «malísimo», modelled on the YouTube app): one search door in the bar with his recent searches (`search.js`, `recent_queries`), the results as one feed with a ⋮ sheet inside the card (`feed.js`, `sheet.js`), the watch page — seek bar on the player's own clock, title, Seguir, chips, «A continuación» (`watch.js`) — and its stylesheet (`style_phone.js`), a slim mini-player, the playlist row on a narrow card; activity +39 py/+147 js 2026-11-13 V2-898 (4.530, operator's yes 2026-11-13): Activity as a stable base app — the strap in use, locale numbers, heart-rate sparkline, 7-day bars, a row's summary, sensors before the claim; timer −48 js 2026-11-13 V2-884 step-5 audit P3 (4.513): the localStorage copy went — the store is the truth (lowered); activity +5 js 2026-11-13 V2-884 step-5 audit P2-2 (4.522): the activity card says WHERE it is recorded as it paints it (`recorder`: here only with a live session), and repaints when its session starts or fails; activity +11 js 2026-11-13 V2-884 C8 step 5 (4.520): the activity card says whether one runs, which, and whether THIS screen records it (`reportShown`); timer +10 js 2026-11-13 V2-884 C8 step 5 (4.513): the timer says the phase its own countdown shows (`reportPhase`); youtube +21 js 2026-11-13 V2-884 1b audit: his hand said from the player's focus, a rebuilt player is a new one, a replaced player's queued message dropped; +1 py/−14 js 2026-11-13 V2-884 1b: his hand on the player is adopted by the state door (`player_adopt` replaces `player_audio` and the card's own `ytAudio`); +3 py/+20 js 2026-11-13 V2-884 1a audit: the memory of what was said is the mount's, a new player forgets the old one's and acks only after it spoke, the face reported on his click, the gesture unlock armed by the facts; −36 py/+59 js 2026-11-13 V2-884 1a (4.502): the player reports what it shows through the card's state door (`js/report.js`, its wiring in player/controls/widget) and «blocked» became a derived fact (the stored flag, `state_line` and `digest_line` gone); youtube +9 py/+0 js 2026-11-13 V2-877 #10 (4.500): an app's answers read the UI pack through one door (`widgets/say.py`) instead of Spanish literals — youtube, navegador, results, musica, agenda, contactos, producers; youtube −27 js 2026-11-13 V2-882: its bar is the house bar (its own ⋯ menu and the 620/460 tiers gone); youtube +343 js 2026-11-12 V2-885 (4.495): the video app works like the music app (bar module, mini-player, third stylesheet, queue controls, new-list form, catalogue, empty states); youtube +9 py 2026-11-11 V2-886 fila 6: the player report is the state the brain reads; search +23 py / +39 js 2026-11-11 V2-877 #12 (4.467): a search card shows its own state; youtube +17 js 2026-11-11 V2-876 P-24 (4.471): the phone player; timer +16 js / clock +16 js 2026-11-11 V2-876 P-33 (4.463/4.464): the timer's own starts, the clock's zone by name; +15 js 2026-11-10 V2-873 (4.441): the card and its own <video> report what they play (`ytState`); activity (217, 194) 2026-11-12 V2-890 F1 (4.493): new — the ride/run/walk/drive he starts, read by the device bridge
     # +10 V2-833 F0: the page lookups report what they got (map, markets, search: +2 each)
}


def _lines(p: Path) -> int:
    return p.read_text(encoding="utf-8").count("\n") + 1


def _widgets() -> dict[str, Path]:
    return {d.name: d for d in sorted(WIDGETS.iterdir())
            if d.is_dir() and not d.name.startswith(("_", ".")) and (d / "manifest.json").is_file()}


def _files(d: Path):
    for p in sorted(d.rglob("*")):
        if p.suffix in (".py", ".js") and "__pycache__" not in p.parts and "_data" not in p.parts:
            yield p


def _over(sizes: dict[str, int]) -> list[str]:
    bad = []
    for rel, n in sorted(sizes.items()):
        cap = GRANDFATHERED.get(rel, PY_MAX if rel.endswith(".py") else JS_MAX)
        if n > cap:
            bad.append(f"{rel}: {n} > {cap}")
    return bad


def _sizes() -> dict[str, int]:
    return {p.relative_to(WIDGETS).as_posix(): _lines(p) for d in _widgets().values() for p in _files(d)}


def _totals() -> dict[str, tuple[int, int]]:
    out = {}
    for wid, d in _widgets().items():
        py = sum(_lines(p) for p in _files(d) if p.suffix == ".py")
        out[wid] = (py, sum(_lines(p) for p in _files(d) if p.suffix == ".js"))
    return out


def test_no_widget_file_is_over_its_shape():
    assert not _over(_sizes()), "split it into a folder of concerns: " + "; ".join(_over(_sizes()))


def test_no_widget_grows_and_every_widget_has_its_number():
    totals = _totals()
    assert set(totals) == set(CEILINGS), f"a widget without a ceiling (or one gone): {set(totals) ^ set(CEILINGS)}"
    grew = [f"{w}: {totals[w]} > {CEILINGS[w]}" for w in totals
            if totals[w][0] > CEILINGS[w][0] or totals[w][1] > CEILINGS[w][1]]
    assert not grew, grew


def test_a_grandfathered_file_only_shrinks_and_leaves_the_list_when_it_fits():
    sizes = _sizes()
    stale = [rel for rel in GRANDFATHERED if rel not in sizes or sizes[rel] <= (PY_MAX if rel.endswith(".py") else JS_MAX)]
    assert not stale, f"these fit the shape now (or are gone): take them off GRANDFATHERED: {stale}"


# ── what the model can do is what the hand can do (screen-scoped actions, 2026-11-22) ─────────────────────────────────
# An action may declare `"on": [<screen>…]` — values of its widget's `state.report.screen` enum — and is then offered
# only while that screen is reported (`brief._offered_action_names`). Every action a widget's JS fires is declared, and
# every handler of its JS reaches an action — or it is counted below, and the count only goes down.

#: widget → handlers (`onclick` / `oninput` / `onchange`, and their `addEventListener`) that reach no action. Measured
#: 2026-11-22; lower it when one becomes an act, never raise it. What they are, by widget: activity — the strap picker
#: and a history row folded open; agenda — the slot and day pickers of the grid, a meeting's detail fields, the task
#: lists' inline editors and second-click confirms; archivos — copy a path, the connectors door, download a copy;
#: contactos — the add-to-group picking mode, «see more» of the list and rails, the inline editors before their act,
#: the sources screen and its back; fotos — the connectors door and an upload picker; map — zoom ±; mensajeria — the
#: settings panel and density profile, the new-chat/new-group forms, the chat search box, attachments, a long message
#: unfolded, a voice note played, a new mail and its reply as client screens, the narrow rail's drawer; musica — the
#: search box, the result-kind and collection filters (per-screen by design), the sidebar fold, the inline name forms;
#: results — copy ids and «see all / less»; timer — the custom-duration field; youtube — the seek bar, the connectors
#: shelf and back, the new-list form, the search focus and its back arrow, the ⋮ sheet, full screen (INI-042 #53).
#: cycling (2026-11-27, V2-901) — the map's zoom ±, the segment editor's name field, the button helper and its
#: two-tap «Sure?» confirm.
CLIENT_ONLY = {"activity": 3, "cycling": 4, "agenda": 27, "archivos": 5, "contactos": 23, "fotos": 2, "map": 1,
               # mensajeria +7 2026-11-28 (V2-955 M3): presentation-only controls of the one inbox — the search toggle,
               # the ⋯ settings, the new-chat pencil and its two tabs, a quote's ✕, a menu's dim; the mail client still lives
               # in this card and leaves with M2
               "mensajeria": 32,
               "musica": 17, "results": 3, "timer": 1, "youtube": 22}

_HANDLER = re.compile(r"\.on(?:click|input|change)\s*=\s*"
                      r"|\.addEventListener\(\s*[\"'](?:click|input|change)[\"']\s*,\s*")
_DEF = re.compile(r"function\s+([A-Za-z_$][\w$]*)\s*\("
                  r"|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>")
#: the card's action doors as its JS calls them with a literal name: `ctx.action("x")`, its `act("x")` wrapper, the
#: music card's `fire(ctx, "x")`, and the agenda's `data-a="x"` buttons
_NAMED = re.compile(r"(?<![\w$.])(?:ctx\.action|act|fire)\(\s*(?:ctx\s*,\s*)?[\"']([a-z][a-z0-9_]*)[\"']\s*[,)]"
                    r"|dataset\.a\s*=\s*[\"']([a-z][a-z0-9_]*)[\"']")
#: a wrapper of the action door is a short function that calls it (a long one is a painter whose buttons do)
_WRAPPER_MAX = 300


def _balanced(t: str, i: int, o: str, c: str) -> str:
    d = 0
    for j in range(i, len(t)):
        d += (t[j] == o) - (t[j] == c)
        if d == 0 and t[j] == c:
            return t[i:j + 1]
    return t[i:]


def _body(t: str, i: int) -> str:
    """The handler expression at `i`: an arrow or function body, else the name it hands over."""
    s = t[i:i + 400]
    m = re.match(r"(?:async\s*)?\(?[^=;{]*?\)?\s*=>\s*|(?:async\s*)?function\s*\w*\s*\([^)]*\)\s*", s)
    if m:
        k = i + m.end()
        if k < len(t) and t[k] in "{(":
            return _balanced(t, k, t[k], "}" if t[k] == "{" else ")")
        e = re.search(r"[;\n]", t[k:])
        return t[k:k + (e.start() if e else 200)]
    m = re.match(r"[A-Za-z_$][\w$.]*", s)
    return m.group(0) if m else s[:80]


def _js(d: Path) -> list[str]:
    return [p.read_text(encoding="utf-8") for p in _files(d) if p.suffix == ".js"]


def _defs(texts: list[str]) -> dict[str, str]:
    out = {}
    for t in texts:
        for m in _DEF.finditer(t):
            out[m.group(1) or m.group(2)] = (_balanced(t, t.find("{", m.end()), "{", "}") if m.group(1)
                                             else _body(t, m.start() + m.group(0).index("=") + 1).lstrip())
    return out


def _reaches_an_action(texts: list[str]):
    defs, known = _defs(texts), {"ctx.action", "act"}
    while True:
        door = re.compile(r"(?<![\w$])(?:" + "|".join(map(re.escape, sorted(known))) + r")\s*\(")
        new = {n for n, b in defs.items() if n not in known and len(b) <= _WRAPPER_MAX and door.search(b)}
        if not new:
            return lambda b: bool(door.search(defs.get(b.strip(), b) if re.fullmatch(r"\s*[\w$]+\s*", b) else b))
        known |= new


def _client_only(texts: list[str]) -> int:
    reaches = _reaches_an_action(texts)
    return sum(1 for t in texts for h in _HANDLER.finditer(t) if not reaches(_body(t, h.end())))


def _manifest(d: Path) -> dict:
    return json.loads((d / "manifest.json").read_text(encoding="utf-8"))


def test_every_screen_an_action_is_on_is_one_its_widget_reports():
    from widgets import state_decl
    bad = []
    for wid, d in _widgets().items():
        man = _manifest(d)
        on = {n: sp["on"] for n, sp in (man.get("actions") or {}).items() if isinstance(sp, dict) and "on" in sp}
        if not on:
            continue
        kind, screens = state_decl.type_of(state_decl.report_fields(man.get("state") or {}).get("screen"))
        bad += [f"{wid}: declares `on` and no `state.report.screen` enum"] if kind != "enum" else []
        bad += [f"{wid}.{n}: on {v!r}" for n, v in on.items()
                if not (isinstance(v, list) and v and all(s in (screens or ()) for s in v))]
    assert not bad, bad


def test_every_action_a_widget_js_fires_is_declared():
    bad = {wid: sorted({m.group(1) or m.group(2) for t in _js(d) for m in _NAMED.finditer(t)}
                       - set(_manifest(d).get("actions") or {}))
           for wid, d in _widgets().items()}
    assert not {w: v for w, v in bad.items() if v}, bad


def test_every_handler_reaches_an_action_or_is_counted_and_the_count_only_shrinks():
    got = {wid: n for wid, d in _widgets().items() if (n := _client_only(_js(d)))}
    grew = {w: f"{n} > {CLIENT_ONLY.get(w, 0)}" for w, n in got.items() if n > CLIENT_ONLY.get(w, 0)}
    assert not grew, f"a control that changes what the widget shows is a declared action (`ctx.action`): {grew}"
    shrank = {w: f"{got.get(w, 0)} < {n}" for w, n in CLIENT_ONLY.items() if got.get(w, 0) < n}
    assert not shrank, f"lower CLIENT_ONLY to what it is now: {shrank}"


def test_disarm_the_three_screen_ratchets_see_what_they_guard():
    texts = ['b.onclick = ()=>{ S.kind = k; fill(); };', 'c.onclick = () => ctx.action("show_view", {kind: k});',
             'const go = (n) => ctx.action("open", {n}); r.onclick = () => go(1);', 'x.onclick = save;',
             'function save(){ act("save_draft", {}); }']
    assert _client_only(texts) == 1                         # only the chip that sets a JS variable
    assert sorted(m.group(1) for t in texts for m in _NAMED.finditer(t) if m.group(1)) == ["open", "save_draft",
                                                                                         "show_view"]


def test_disarm_an_oversize_file_is_named(monkeypatch):
    assert _over({"x/data.py": PY_MAX + 1, "x/js/a.js": JS_MAX}) == [f"x/data.py: {PY_MAX + 1} > {PY_MAX}"]
    monkeypatch.setitem(GRANDFATHERED, "x/old.py", 634)
    assert _over({"x/old.py": 635}) == ["x/old.py: 635 > 634"]
