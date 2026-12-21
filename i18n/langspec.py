"""LangSpec — the per-language table of everything the agent says and reads (V2-778 F1, 2026-10-01).

Moved out of `i18n/langs.py` (994 lines, over the 900 a new file may reach): the dataclass that declares every
field a language provides (its spoken lines, its fillers, its detectors' vocabulary), unchanged. `i18n.langs`
imports it back and keeps the instances (`LANGUAGES`) and the accessors, so `from i18n.langs import LangSpec`
still works.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class LangSpec:
    code: str                      # our language code (es, en, …) — Whisper/Voxtral/Deepgram/Cartesia language
    name: str                      # English name (logs/UI)
    native: str                    # native name (UI)
    kokoro_lang: str               # Kokoro lang_code (a/e/…)
    whisper_prompt: str            # Whisper initial_prompt in this language (anti-hallucination + accents)
    reply_directive: str           # instruction appended to the brain so it replies in this language
    warm: str                      # short warm phrase for the Metal TTS model
    mission: str = ""              # Zaelar's MISSION/identity (3-4 sentences) IN THE OPERATOR'S LANGUAGE — section A
                                    # of the composite STATE (memory.compose_state). It lives here (the single language source)
                                    # and is SEEDED into memory (state.mission) at startup; the prompt NEVER
                                    # hardcodes it in English. BOTH brains use it as part of the shared state.
    # V2-210: when the turn had to consult a source and could not. Worse response, better information.
    unverified_fact: str = ""
    #: The second honest wording, said instead of `unverified_fact` when that was our last answer — never «say it
    #: again» for a clear question whose figures could not be backed (the conversation manager, V2-941).
    unverified_fact_alt: str = ""
    #: What replaces a sentence whose figure had no source after one round to read it (D11): the figure was not said,
    #: and it will be looked up. The rest of the reply goes out.
    figure_looked_up: str = ""
    #: The names this language gives a duration's units — (hours, minutes, seconds), each a tuple, symbols included —
    #: so a figure read from a text in this language knows «1 h 20 min» is 80 minutes (the conversation manager's
    #: figures, `nucleo/conversation_host/figures.py`). Data, read for every language: a source is not in his.
    duration_units: tuple = ()
    number_format: dict = field(default_factory=dict)  # Keep the convention ready on the speech path.
    #: Said once when he left half a thought and its rest never came (the conversation manager, V2-941): never a
    #: silence after a fragment cut mid-idea.
    listening: str = ""
    #: Said, minimal, when his TYPED line was a stop the model chose and nothing more (the conversation manager, plan
    #: v3.2 §3): a typed order is never met with nothing; a spoken one is met with silence.
    stopped: str = ""
    #: The forms of his order to stop listening (the attention grammar's), as key terms for the speech provider: a
    #: short «cállate» the provider misses is a «mmm», and his stop never arrives (the conversation manager, V2-941).
    stop_keyterms: tuple = ()
    #: What the AGENDA says when it refuses to write (V2-689). These were hardcoded Spanish inside
    #: `widgets/agenda/data.py`, which is the exact shape V2-676 ruled against — the operator running his
    #: agent in English was answered by our own canned lines in Castilian. A widget's refusal is a text the
    #: operator HEARS, so it belongs in the table that gets translated when a language is initialised, not
    #: in an `_en` ternary that can only ever know the two languages this repo happens to ship.
    agenda_no_data: str = ("")
    agenda_no_title: str = ""
    agenda_series_scope: str = ""
    agenda_series_left: str = ""
    #: A DESTRUCTIVE widget action that arrived with no selector (V2-705, `widgets/contract.py`). The
    #: operator hears this instead of «done» — and instead of losing everything, which is what an empty
    #: `cancel_meeting` did to his Google Calendar on 2026-09-15. `{options}` is the widget's own menu.
    widget_selector_missing: str = ("")
    #: A rule he stated that no gate can apply yet — a permission about one person (V2-852 M4): it is kept as a note,
    #: and the agent says so instead of claiming it (session 94be1e1e: «no more confirmations» and it still asked).
    rule_kept_not_applied: str = ""
    widget_selector_missing_bare: str = ""
    #: The same guard when IT ITSELF failed (V2-710 T0.3). `contract.guard` used to answer «proceed» on any
    #: internal error, so a destructive action whose contract could not be read ran with an empty selector —
    #: the exact pre-V2-705 state, in silence. It now fails CLOSED for anything destructive, and this is what
    #: the operator hears: the action did not run, and it is worth saying again rather than doing it blind.
    #: V2-879 — a card act whose call filled none of its declared slots: nothing was done, and the turn says so.
    widget_slots_unfilled: str = ""
    #: the call named something its act does not declare: a value outside its set ({options}: its values) or a field
    #: it does not read (`widgets.contract.undeclared`, V2-950 S0)
    widget_undeclared: str = ""
    #: V2-883 — a periodic job the order names and the scheduler does not hold (`{options}`: the ones it does), none
    #: at all, or a schedule that never parsed: the mouth says it instead of «done».
    cron_no_match: str = ""
    cron_none: str = ""
    widget_guard_error: str = ("")
    #: The TITLE an errand writes on the meeting it just agreed with a third party (V2-692). It lands in
    #: the operator's agenda and, through the connector, in his real Google Calendar — a row only HE can
    #: delete — so it is a text he reads and belongs here rather than in an f-string inside the errand.
    #: `{name}` is the other person, as the directory or the conversation names them.
    errand_meeting_title: str = ""
    # V2-676 — the whole model chain is dry. SHORT on purpose: the detail (which model, how to top it up, the
    # way into the settings) belongs on the screen, in the operator's own language and with a button, not in a
    # spoken sentence full of config keys — which is exactly what he heard, in Spanish, in an English session.
    no_model_provider: str = ("")
    # V2-676 — THE SENTENCES THAT USED TO BYPASS THIS TABLE. Every one below was a Spanish string literal at
    # its own delivery point, spoken or written to the operator verbatim whatever language he had chosen.
    # Measured on his English session (`af4429e0`, 2026-09-11): he heard «Esa tarea no ha podido completarse
    # por un fallo del proveedor» and «Me he quedado sin proveedor de modelo… ponlo en `fast.providers`» in the
    # middle of a conversation held entirely in English. The table was never wrong — English overrides all 56
    # of its fields — these sentences simply never asked it.
    #
    # The chain is dry (`{names}` = credentialed rungs the self-host rule is silencing, V2-244).
    no_model_provider_suppressed: str = (
        "")
    # The model's own health, as the operator reads it (banner) and hears it (spoken) — `voice/llm_health.py`.
    model_credit_banner: str = ""
    model_credit_line: str = ""
    model_auth_banner: str = ""
    model_auth_line: str = ""
    model_outage_banner: str = ""
    model_outage_line: str = ""
    # A background worker that did not finish — `nucleo/workers/handoff.py`. THE one he heard.
    worker_context_full: str = ("")
    worker_provider_problem: str = ("")
    worker_failed: str = ("")
    # V2-682 — THE CONFIRM GATE AND THE SPEND GATE. Both were hardcoded Spanish in `nucleo/danger.py` and in
    # the voice provider, and the operator heard them verbatim in the middle of an English session
    # (2026-09-12, 20:07 and 20:45): «¿Vacío la agenda entera? Es permanente.» → «Vale, no toco nada.», and
    # «Esto mueve dinero («Yeah. Can you pay, uh, can you pause?») y no hago ningún cargo sin tu OK… ¿Sigo?»
    # — the money gate, in Spanish, fired by the STT mishearing «pause» as «pay».
    spend_confirm: str = ("")
    irreversible_confirm: str = ("")
    #: V2-857 phase 3 — the two DECLARED answers to a consent question on a row (its candidates: the manager's `task_say` picks one for a one-step question of its own,
    #: the screen shows them as buttons); never read from his words.
    answer_yes: str = ""
    answer_no: str = ""
    # …and what he asked for while a widget was being built is applied to it afterwards (three-tasks, 2026-10-11).
    # his words on a live errand's progress note go to its worker: say what happens next (search-buy-watch, 2026-10-14)
    errand_relayed_next: str = ("")
    # V2-757 — TOUCHING A CARD OF HIS IS ASKED FIRST. Measured live (session f84f91ef, 2026-09-23): with
    # the mic open the operator dictated a design brief to ANOTHER conversation, and the turn read it as
    # his to us — «lo mando hacer», a Brain Worker started rewriting the video card, and his «Olvídate de
    # eso, no va por ti» arrived when the task had already been running for a minute. His rule, from that
    # same day: «recuerda que hay que pedir confirmación siempre que pidamos crear un widget o modificar
    # un widget… que sea algo de sistema, porque así nos evitaremos que se empiecen a generar widgets por
    # ahí fuera de cualquier manera». The question is phrased the way HE put it — «si no me equivoco me
    # estás pidiendo que modifique esto» — because its whole job is to let him say NO.
    widget_build_confirm: str = ("")
    widget_change_confirm: str = ("")
    # V2-812 T-03 — an errand that would start from a line that was not clearly his request to the agent (talk
    # between passengers, an «eso es» after a statement) is asked first, naming what would start.
    errand_unaddressed_confirm: str = ""
    # ── V2-707 F6 — THE CONFIRM GATE'S OWN SENTENCES ────────────────────────────────────────────────────
    # V2-682 moved `danger.py`'s two gates here and left the OTHER gate — the one that asks about a widget's
    # own data — composing its prose inside `widgets/confirm_gate.py`. Measured on
    # 2026-09-16 (session 080b96a7): thirty seconds after «Do not speak Spanish», the operator heard «Voy a
    # borrar 5 citas del 2026-09-17. Es permanente. ¿Las borro?» (i=10765) and, before that, «No hay ninguna
    # cita que borrar en ese tramo» (i=10600). Neither is a `notify`/`say` call nor an assignment to a spoken
    # field — they are RETURN values, which is the one shape V2-682's ratchet still cannot see, so the leak
    # was invisible until he heard it.
    #
    # The sentences arrive in PIECES on purpose: the span («del 17» vs «del 17 al 20»), what is kept and the
    # plural are all decided by the DATA, and a language that words them differently has to be able to say
    # so. Composing them from fragments of this table is the only way that stays true in a language nobody
    # in this repo speaks.
    sweep_confirm_one: str = ""
    sweep_confirm_many: str = ""
    sweep_where: str = ""
    sweep_span_one: str = ""
    sweep_span_range: str = ""
    sweep_keeping: str = ""
    sweep_keeping_more: str = ""
    sweep_nothing: str = ""
    sweep_nothing_keeping: str = ("")
    sweep_confirm_bare: str = ""
    #: THE CONTRADICTION (V2-707 F6). The order named a number and the radius resolved to a different one, so
    #: there is nothing to say yes to — see `confirm_gate.scope_mismatch`.
    scope_mismatch: str = ("")
    #: The generic tail of any confirmation, when the manifest resolved which item it is about.
    data_confirm_item: str = ""
    #: A `confirm_q` from a manifest that is not phrased as a question already.
    data_confirm_needs_q: str = ""
    #: A send's question (V2-950 P5b): its text as a piece where the act's own verb leaves room for it, and the note
    #: that a text cut at `confirm_gate.SPOKEN_TEXT` goes on (D-11: today's 180, the whole text on screen).
    q_text: str = ""
    q_text_more: str = ""
    #: WRITING to a person with an objective (V2-683): the question is also the mandate for the exchange.
    send_to_confirm_mandate: str = ("")
    widget_delete_confirm_named: str = ""
    widget_restore_confirm: str = ""
    # Demo pass 62, S1: «Tienes 2 abiertas: ¿cuál te enseño…?» was spoken in Spanish to an English operator — the
    # two «which card?» questions of `widgets/instances.py` were literals.
    instances_which_show: str = ""
    instances_which_close: str = ""
    instances_or: str = ""
    #: V2-812 T-06 — two cards of one piece that say the same thing are told apart by their place, never by id.
    instances_nth: str = ""
    widget_restore_nothing: str = ""
    cluster_connect_confirm: str = ("")

    # ── V2-709 — WHAT THE PROVIDER ASKS BACK, AND THE ANSWERS IT GIVES ──────────────────────────────────
    # The sibling leak of the V2-707 F6 one, found the same way — by him hearing it. Session `234457a3`,
    # 2026-09-16: an English session, and eight turns of «¿Cuál exactamente? Tengo Cita Agencia
    # Tributaria…», ending in «Why are you speaking Spanish?» twice.
    # These are not `notify`/`say` calls and not RETURN values either: they are ASSIGNMENTS to
    # `clarify["msg"]` inside `providers/nucleo.py`, a third shape the prose ratchet could not see — so it
    # now watches that field by name, and this is the table it reads from.
    #: The item reference did not resolve: the candidate list, or the bare question when there is none.
    ask_which_item: str = ""
    #: The turn's RECEIPT (V2-781, `card_receipt`): the cards a turn changed that its reply did not account for.
    receipt_closed: str = ""
    receipt_left: str = ""
    receipt_left_none: str = ""
    receipt_and: str = ""
    #: V2-854 F4 (V2-852 T21) — the errand door refused because the agent is stopped (⏻).
    errand_not_started_stopped: str = ""
    #: V2-854 F4 — a message that did not leave says its REAL cause; a link failure is retried once on reconnect.
    send_link_down: str = ""
    send_refused: str = ""
    send_retried_ok: str = ""
    send_not_retried: str = ""
    #: V2-851 §3a — his words were bound to the question a task waits on (the task resumes with them), and a doubt
    #: about WHICH waiting task they answer is asked, naming the tasks ({among}).
    #: A message to a cluster held for his word ({name}, {to}: « a <peer>» or "", {text}); and a rows expression over
    #: several rows that needs his word ({n}, {collection}, {names}: « (a; b)» or ""). Both were Spanish literals.
    cluster_send_confirm: str = ""
    cluster_send_to: str = ""
    rows_many_confirm: str = ""
    #: V2-877 #2 — his answer named a question that was already answered: said once, never «passed on».
    answer_already_given: str = ""
    #: V2-931 — a send's ONE confirmation, asked by the exit door when the worker has it ready ({who}: his contact).
    send_ready_confirm: str = ""
    send_ready_confirm_many: str = ""
    asked_again_unconfirmed: str = ""   # V2-950 E1: an approved act cut while it ran is asked again, saying so
    media_look_now: str = ""    # INI-042 H5: after an urgent message said over what sounds, the yes/no it asks (yes = it stays paused)
    later_parked: str = ""      # a task kept for later says what and when ({what}, {when})
    later_needs_you: str = ""   # a scheduled task that did not run: what, when, why, and his yes runs it ({what}, {when}, {why})
    later_why_late: str = ""    # …because the engine reached it this late ({minutes})
    later_missed: str = ""      # a one-shot with `if_late: drop` missed while off: what, when ({what}, {when})
    later_said_late: str = ""   # a reminder told late, saying how late ({minutes}, {say})
    later_why_unasked: str = ""   # …because the door would ask now and nothing was asked when it was scheduled
    later_why_changed: str = ""   # …because what would run now differs from what he approved
    later_why_interrupted: str = ""   # …because the process stopped while it ran
    later_goal_not_run: str = ""      # a `goal` timed row's fire that did not run: what and why ({what}, {why})
    later_why_not_started: str = ""   # …because its worker could not be started
    later_refused_past: str = ""     # a «Programar» time already passed: pick one still to come (he reads it under his text)
    later_refused_too_far: str = ""  # …further than the 30 days a task may be kept
    later_refused_bad_time: str = ""  # …a time that cannot be read
    send_when: str = ""         # « mañana a las 10:12»: a send asked for later says when ({day}, {hm})
    send_when_date: str = ""    # « el jueves 4 a las 10:12»: the same, three days or more ahead ({date}, {hm})
    #: V2-931 — the RECORD line of an answered confirmation, said to him («You confirmed with a yes»; `{name}` may still appear: his first name, else `operator_generic`).
    ask_confirmed: str = ""
    ask_refused: str = ""
    operator_generic: str = ""
    #: …and the other lines of a send, all the engine's: his yes was taken, the connector's receipt, a refusal.
    send_done: str = ""
    send_failed: str = ""          # {why}: the connector's own reason
    send_other: str = ""           # {why}: who the receipt's chat belongs to — it left, to somebody else
    send_unconfirmed: str = ""
    #: The same moments of an act that leaves and is NOT a message (a group created): told as what he asked for.
    act_done: str = ""
    act_failed: str = ""           # {why}: the service's own reason
    act_unconfirmed: str = ""
    #: refactor2710-07 — the model stopped the errand and the brief, unsure, read otherwise: asked, never refused silently.
    #: refactor2710-99 — the stop backstop stopped an errand the model did not: said alone, or after the model's words.
    task_cancelled_by_him: str = ""   # V2-852 T07 — his cancel button on a running process: said once, {title}
    errand_settled_phase: str = ""    # T-29: the process line, {words} = his decision
    errand_stopped_by: str = ""       # V2-852 T05: a stopped row's outcome, {words} = his words that stopped it
    #: The mute backstop's LAST resort — what he hears when even the backstop that composes «never mute»
    #: raised. Found by the same ratchet pass, in the same file, in an English session.
    still_on_it: str = ""
    say_again: str = ""
    #: E0 — the body could not be reached from the voice process: the host is slow, his words were heard.
    brain_slow: str = ""
    # The FIRST TURN's note (A7, 2026-11-12): the user-role line that opens a session, written as a SYSTEM note in
    # his language — never kept as his words (`i18n/kickoff.py`). A Spanish one primes a Spanish reply on
    # turn one; what the greeting says is the introduction phase's block, not this line.
    kickoff_prompt: str = ("")
    # The READY WORD: one short word the voice plays the instant its ears and mouth are live («Hey», «Hola», «Listo»), so
    # he knows he can start. A pool, one picked at random and never the previous one twice in a row; not a turn, never
    # kept in the history (`voice/engine/speech/ready_word.py`). Absent in a language → that language plays none.
    ready_words: tuple = ()
    # What a worker session says when it ENDS badly — `nucleo/workers/session.py`, four Spanish literals.
    worker_context_lost: str = ("")
    worker_relay_failed: str = ("")
    worker_no_relay: str = ("")
    # The worker chain ASLEEP (every tier in cooldown): what a turn says instead of «still on it», and what an
    # errand refused for it says once it is parked to resume at the reset time (`nucleo/workers/quota_wait.py`).
    worker_chain_asleep: str = ("")
    worker_chain_asleep_again: str = ""
    worker_chain_parked: str = ""
    worker_chain_parked_short: str = ""
    worker_chain_resumed: str = ""
    worker_gave_up_context: str = ("")
    worker_command_denied: str = ("")
    worker_stalled: str = ("")
    worker_spinning: str = ("")
    worker_died_twice: str = ""   # V2-851: its process died again after being resumed once
    worker_gave_up_provider: str = ("")
    # An errand that DIED while the reply promising it was being written.
    death_line: str = ""
    widget_refused: str = ""
    # The browser's own login ceremony — `widgets/navegador/owner.py`.
    login_opened: str = ("")
    login_not_saved: str = ""
    # V2-822 — no browser window can reach him (no display here, no connected daemon that can open one).
    login_needs_daemon: str = ""
    # The browser owner's own three sentences (V2-682) — all f-strings at a `notify` call, which is the
    # shape the prose ratchet could not see until it learned to join an f-string back together.
    login_left_halfway: str = ("")
    login_already_in: str = ""
    # A restart caught a widget half-built — `widgets/server_api.py`.
    data_ack: str = ""       # short "done" when a widget data-op ran with no spoken content of its own (V2-026)
    # V2-743 — what the receipt of a CONFIRMED irreversible op says when it settles; `op_unknown` is the one that
    # did not exist at all, which is why a pool timeout could only be reported as nothing.
    op_failed: str = ""
    op_unknown: str = ""
    # Demo pass 47: the agenda's digest labelled tomorrow «(mañana, miércoles)» in an English session, and the reply
    # opened «mañana miércoles 30 you've got…». How far a date is travels in the language the agent speaks.
    day_today: str = ""
    day_tomorrow: str = ""
    day_after_tomorrow: str = ""
    day_in_days: str = ""
    weekdays: tuple = ()
    # V2-603: the mute backstop with no background task running had exactly one line, «Perdona, ¿me lo repites?»,
    # and said it every single time — four times in ninety seconds on the operator's engine (2026-09-06, session
    # e1acdcca), blaming his SPEECH for a turn the model returned empty. These say the honest thing: the fault was ours.
    mute_lines: tuple = ()
    # V2-950 F: a run that ACTED and lost its answer says what landed, never «say it again» — each act by its card
    # ({card}, else `acted_what`): confirmed, a confirmed removal, or asked and not confirmed; «it can be undone» only
    # for a fully verified set with undo on every act. Incomplete receipts retain the exact pack lines (C4w).
    acted_done: str = ""
    acted_navigation: str = ""
    acted_step: str = ""
    acted_removed: str = ""
    acted_unconfirmed: str = ""
    acted_running: str = ""        # P4: his yes is running past the answer's wait — said under way, its receipt later
    acted_declined: str = ""       # P4: his no — nothing was done
    said_no: str = ""              # INI-083: the line his no to our question is told in, alone (never a lost answer)
    acted_already: str = ""        # P5: nothing was left to go — it already was so
    acted_undo: str = ""
    acted_what: str = ""
    acted_let_go: str = ""       # V2-941 Q3 — after what landed, his stop: it stopped there (true whatever is left)
    acted_not_done: str = ""     # V2-941 Q3 — after what landed, an automatic end: it did not reach its end
    order_let_go: str = ""       # V2-941 Q3 — his stop dropped an order with nothing done yet: `{what}` its words
    # PROACTIVE DELIVERY (finding 2026-07-23: nucleo/pulse/loop.py, nucleo/pulse/sparks.py, and connectors/messaging/notify.py
    # spoke with fixed Spanish f-strings without going through this catalog — deaf to a language change). These are
    # SPOKEN phrases initiated by zaelar itself (the operator did not request them in this turn): worker questions,
    # budget timeouts, spontaneous sparks, and messaging notices. Placeholders use `.format(...)`.
    worker_ask_named: str = ""
    return_head: str = ""      # the digest when he comes back: its head, then its parts (`pulse/notice_return`)
    return_done: str = ""      # …what ended since he left ({what})
    return_running: str = ""   # …what still runs ({what})
    return_waiting: str = ""   # …the questions that wait on him ({what})
    return_more: str = ""      # «and N more» after the names a part lists ({n})
    worker_ask_reminder: str = ""   # the pulse re-tells the newest open question while he is there ({question})
    worker_ask_generic: str = ""
    # A worker's action that needs his yes (`nucleo/cli/worker_policy.py`) — they were Spanish literals and reached
    # an English session as «El worker quiere hacer «delete_file»… ¿Lo autorizas?» (demo pass 2026-09-28).
    worker_confirm_widget: str = ""
    worker_confirm_generic: str = ""
    worker_confirm_widget_uses: str = ""       # installing a widget that reads his data (`widgets/access.asks`)
    # An act in HIS name toward somebody he never named in this errand (`nucleo/on_his_behalf.py`).
    worker_confirm_on_behalf: str = ("")
    # V2-851 F2 §4a — an act that leaves after the worker read a stranger's text (`nucleo/workers/exit_gate.py`).
    worker_confirm_tainted: str = ""
    worker_binding_shown: str = ""
    # V2-851 F2 §6 — a worker proposes a standing rule; it is written only on his yes (`nucleo/workers/rules_bridge.py`).
    worker_confirm_rule: str = ""
    # V2-776 D2 — said by the pulse when a worker goes SILENT (no event at all for STUCK_SECS). The stall
    # watchdog stops it a couple of minutes later and it is restarted ONCE (`workers/relay.restart_stalled`).
    worker_stuck: str = ("")
    # V2-851 — said by the pulse when a task that waited for his answer passes its deadline (the rule
    # `answer_wait_days`) and is closed through `circuit.settle`: never closed in silence. `{goal}`, `{days}`.
    task_wait_expired: str = ("")
    task_wait_expired_minutes: str = ""   # the same close of a wait shorter than a day (a message's). `{goal}`, `{minutes}`
    task_life_over: str = ("")      # INI-078 #5 — an open task whose `lives_until` passed: archived, said once. `{goal}`
    task_pause_expired: str = ("")  # V2-941 Q5 — a task he paused and never told to go on, closed at the wait's end. `{goal}` `{days}`
    task_orphaned: str = ("")       # V2-941 Q1 — a task nothing carries any more (its process ended unsignalled): ended, said once. `{goal}`
    voice_lag_notice: str = ("")   # T-30: the voice fell behind real time; background work was paused
    worker_stuck_stop: str = ("")    # the same silence when the restart was already spent: the watchdog only stops it
    worker_stuck_watch: str = ("")   # the watchdog is off (`ZAELAR_WORKER_STALL_S=0`): nothing will act on it
    spark_pending: str = ""
    generic_task: str = ""        # fallback for {goal} when the worker has no title of its own
    someone: str = ""              # fallback for {sender} when the connector provides no sender
    msg_notice_single: str = ""
    msg_notice_single_urgent: str = ""
    msg_notice_multi: str = ""
    # LEAD-IN FILLERS (2026-07-19): neutral, varied THINKING sounds to fill TTFT silence (~1.1s measured) ONLY when
    # the turn genuinely takes time (timer, `pick_filler`). They NEVER commit to or contradict the real response
    # (they are neutral, not "done/okay"): the actual utterance continues them. Naturalness, not filler everywhere.
    # V2-642 — the pool follows OpenAI's realtime prompting doctrine, which the operator pointed at
    # («OpenAI tiene un agente de voz que es brillante gestionando esos huecos»): a cover DESCRIBES THE
    # ACTION («I'll check that now»), never a bare thinking sound — their explicit avoid-list («Hmm…»,
    # «Let me think…», «One moment while I process…») was literally our old pool, and the 19:27 session
    # showed why: a sound that promises nothing invites «¿a ver qué?» back.
    #
    # V2-716 (2026-09-17) — that doctrine overshot, and the operator measured it: a cover that DESCRIBES an
    # action states something, and a stated thing can be WRONG («Good question…» answered «the one in
    # Telegram»; «I'll check that now…» answered «close everything»). His rule: «palabras más cortas, en plan
    # one second, yes, checking, ok — en español vale, sí, ajá». No conflict once named precisely: V2-642
    # banned MACHINE NOISE («Mmm…», «A ver…»); what survives is the ACKNOWLEDGEMENT («Vale…», «One sec…»),
    # true of every turn and never contradicted by the reply. Length is latency (a cover cannot be cut).
    fillers: tuple = ()
    # Lead-ins for a turn that is an ORDER to act (V2-572). «Déjame ver…» before closing a widget reads as
    # incomprehension — the operator's own words. These commit to nothing either: they promise motion, not a
    # result, so a turn that ends up declining («no puedo cerrar eso, hay un encargo en marcha») still
    # continues them naturally.
    fillers_action: tuple = ()
    # Lead-ins for a SOCIAL/META turn (V2-640) — the operator asks about the CONVERSATION itself or about us
    # («¿qué tal?», «¿de qué me estás hablando?», «¿qué quieres ver?»). A thinking sound here is what produced
    # the 19:27 besugos session: «Déjame ver…» answered «¿qué quieres ver?» and the operator asked what we
    # wanted to see, forever. These open an EXPLANATION or a presence, promise no looking, and the reply
    # continues them («Pues…» → «Pues te decía que…»).
    fillers_social: tuple = ()
    # ACK (V2-716): the turn ANSWERS a question WE just asked («¿cuál de los dos?» → «el de Telegram»).
    # Nothing is being looked up and nothing is being explained — the only honest sound is receipt. Measured
    # 2026-09-17 (sid 928c8761): «The one in Telegram.» got «Good question…», which the operator named as the
    # absurdity that made the whole dialogue read wrong.
    fillers_ack: tuple = ()
    # WORK COVERS (V2-669) — the SECOND cover, spoken at the TOOL SEAM, not before the model. A lead-in is a
    # blind guess made ~1.1 s in; by the time the router hands back a light route we KNOW what we are about to
    # do, and the measured hole is on the far side of that seam: with `deepseek-v4-pro` a web-search turn ends
    # 3.4-5.9 s AFTER the tool fires (7 real voice turns, 2026-09-04..11), and the lead-in's audio is long over.
    # These name the SOURCE, which is information the lead-in could not carry — that is what keeps them from
    # being a second stall («Voy a mirarlo…» then «Miro en agenda…» says something new). Short on purpose: a
    # cover cannot be cut mid-sentence, so its own length is latency (the operator's rule, 2026-09-11).
    covers_widget: tuple = ()
    covers_search: tuple = ()
    covers_recall: tuple = ()
    # The rest of the CATALOG a cover line is chosen from (`nucleo/conversation_host/cover.py`, 2026-11-21): a look
    # among his own things («Lo miro…»), a long piece of work that says so («Esto me va a llevar un rato, voy con
    # ello…»), and a wait on someone else («En cuanto me conteste te lo digo…»). Like the rest, none of them states a
    # result: the reply that follows continues them, whatever it turns out to say.
    covers_look: tuple = ()
    # An act whose outcome we never learned (its door did not answer, a restart cut it), told once when its deadline
    # passes: we do not KNOW — never «it was not done», never resent. `{what}`: the act as its call named it.
    effect_unknown: str = ""
    covers_long: tuple = ()
    covers_wait: tuple = ()
    # V2-674 — the PHRASEBOOK: the set phrases of a relationship (a greeting, «¿qué tal?», «gracias»,
    # «adiós»), with the replies to answer them with. Same reason as `presence_*` widened to the rest of the
    # connective tissue of a conversation, and DATA rather than a regex because Zaelar is language agnostic
    # and a regex is not: a new language is a translation of this table, never a code change. The shape
    # is
    #   {"vocatives": (…), "intents": {name: {"cues": (…), "replies": (…), "bounces"?, "after_bounce"?}}}
    smalltalk: dict = field(default_factory=dict)
    #: The FIRST backed rows of an errand he asked to be told about, said once (`nucleo/errands/first_rows_notice`).
    #: Measured 2026-10-14: boats landed 34 s and kid-friendly activities 18 s after his last turn, and nothing
    #: reached him. The cues are DATA (accent-free, lowercase, matched as substrings): his «tell me» and our «I'll
    #: tell you» — a new language is a translation of these, never a code change.
    first_rows_notice: str = ""
    tell_me_cues: tuple = ()
    tell_you_cues: tuple = ()
    # The spoken confirmation of an already-EXECUTED direct action (the action-map fast lane). Unlike fillers
    # these DO commit — they are only ever spoken after the mutation happened, never as a lead-in.
    acks: tuple = ()
    # SECRETS VAULT (V2-060) — deterministic SPOKEN lines. The secret's value is inserted OUT-OF-BAND
    # (it never passes through the model): `secret_reveal.format(label=…, value=…)`. The others do not contain the value.
    secret_reveal: str = ""           # (F2: voice reading with log redaction)
    secret_shown: str = ""   # F1b: value through the UI, not by voice
    secret_locked: str = ("")
    secret_no_vault: str = ("")
    secret_not_found: str = ""
    secret_saved: str = ""   # after encrypting a new secret
    secret_need_vault: str = ("")                        # attempting to save without a vault yet
    energy_exhausted: str = ("")                                             # 2026-08-09, real accounts only
    energy_unconfirmed: str = ("")      # V2-801: stopped because the lease could not be renewed — NOT an empty account
    #   spoken ONCE if a hold drags on longer than usual (ZAELAR_ACC_NUDGE_S, def 8s — above the real-world p90
    #   pause, 4.9s) — a reassurance, not an action: it never touches the buffer or forces the turn.
    kokoro_voices: list = field(default_factory=list)  # [{label, voice, gender}] native to this language
    kokoro_default: str = ""       # the reliable default voice for this language
