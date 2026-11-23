"""
observability.flows — leer la observabilidad por FLUJOS, no por líneas sueltas.

Un flujo es todo lo que un estímulo desencadena: «enséñame el tiempo en Soria» → transcripción → decisión del
FlashBrain → búsqueda web → apertura del widget → entrega en pantalla. Todos esos eventos comparten
**correlation id** (`corr_id`, el `trace` que nace en `voice/trace.py`), así que la pregunta que de verdad
importa —«¿este flujo acabó bien, cuánto tardó, qué piezas tocó, cuánto costó?»— es una consulta, no una
arqueología a mano por el `.jsonl`.

Solo LECTURA. La escritura la hace `bus/log.py` como sink del bus (un solo escritor, ver `zaelar-memory.md`);
aquí no se abre nunca una conexión de escritura ni se toca el esquema.
"""
from __future__ import annotations

from bus import log as _log

#: What the summaries count, written ONCE (V2-852 T16). The session header and every flow row count these, and
#: `faults()` LISTS exactly these rows — the counter and the list are one predicate, so a number he reads always has
#: the rows behind it. Measured on the first live session on the task engine: the header said 21 errors and 2 failed
#: tasks, the event list showed 3 `kind=error` — the other 18 were `alert` rows with no flow, counted and listed
#: nowhere he could open them.
ERROR_WHERE = "kind IN ('error', 'alert')"
FAILED_TASK_WHERE = "kind = 'task' AND label = 'end' AND json_extract(payload, '$.ok') = 0"
#: A PERSON was here (2026-11-11): what moves the engine's own activity clock (`identity.note_real_activity`) — never
#: the system/pulse families, never work on the engine's own clock (`paced`: a widget's tick, a client state report),
#: nor an older row of a client state report (`ui` from the frontend, stored before it was marked). Any reader of the
#: stored events that asks the same question applies this same predicate — one rule.
REAL_ACTIVITY_WHERE = ("cat NOT IN ('system', 'pulse') "
                       "AND instr(payload, char(34) || 'paced' || char(34) || ': true') = 0 "
                       "AND NOT (kind = 'ui' AND instr(payload, char(34) || 'src' || char(34) || ': ' || char(34) || 'frontend') > 0)")
#: How long after the last real activity a session still counts as ACTIVE: the engine's own idle timeout.
ACTIVE_WINDOW_MS = 5 * 60_000


def is_active(row: dict, now_ms: float) -> bool:
    """A session is ACTIVE while its voice room is up (`voice.up` after the last `voice.down`) or a person did
    something within `ACTIVE_WINDOW_MS`. An open session with only background noise in it is not."""
    up, down = float(row.get("voice_up_ms") or 0), float(row.get("voice_down_ms") or 0)
    if up > down:
        return True
    real = float(row.get("last_real_ms") or 0)
    return real > 0 and now_ms - real < ACTIVE_WINDOW_MS


def _rows(sql: str, args: tuple) -> list[dict]:
    with _log._lock:                      # misma conexión y cerrojo que el escritor: no abrimos una 2ª al fichero
        conn = _log._connect()
        cur = conn.execute(sql, args)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def flows(limit: int = 50, session_id: str = "", user_id: str = "") -> list[dict]:
    """Los últimos flujos, uno por `corr_id`, con su resumen: cuándo empezó, cuánto duró de punta a punta, cuántos
    eventos, qué FAMILIAS tocó, qué actores trabajaron, tokens gastados y si hubo errores.

    `t_ms` es la duración REAL del flujo (último evento − primero), no la suma de latencias: es lo que el
    operador esperó. `families`/`spans` responden «¿por dónde pasó?» sin abrir el detalle.

    `initiator` (`user` | `system`) says WHO started it — his voice, typing or tap vs the system's own work; it is
    declared by the root event (`voice/trace.py::initiator_of`), never guessed from the text.

    `origin` is the ARGUMENT the flow was born with (`voice/trace.py::begin(origin=...)`: `turno`/`ui`/`probe` for
    what the operator does, `kickoff`/`cron`/`proactivo`/`cluster` for what is NOT a request of his, `pulso` for the
    cluster heartbeat/evaluator checking an IDLE conversation on its own timer — unlike `cluster`, a peer actually
    saying something). There is at most ONE `kind='trace'` row per `corr_id` (the root event), so `MAX(CASE...)`
    isolates it without a JOIN. `title` is the text of THAT root event (what triggered the flow), so whoever shows it
    can label the column without guessing from the other events."""
    where = ["corr_id IS NOT NULL", "corr_id != ''"]
    args: list = []
    if session_id:
        where.append("session_id = ?")
        args.append(session_id)
    if user_id:
        where.append("user_id = ?")
        args.append(user_id)
    args.append(int(limit))
    rows = _rows(
        f"""
        SELECT corr_id,
               MIN(ts_ms)                         AS started_ms,
               MAX(ts_ms)                         AS last_ms,
               MAX(ts_ms) - MIN(ts_ms)            AS t_ms,
               COUNT(*)                           AS events,
               -- the flow's own `end` marker is not a family it went through (the Master counts the same way)
               COUNT(DISTINCT CASE WHEN NOT (kind = 'flow' AND label = 'end') THEN cat END)        AS families_n,
               GROUP_CONCAT(DISTINCT CASE WHEN NOT (kind = 'flow' AND label = 'end') THEN cat END) AS families,
               GROUP_CONCAT(DISTINCT span)        AS spans,
               SUM(COALESCE(tokens_in, 0))        AS tokens_in,
               SUM(COALESCE(tokens_out, 0))       AS tokens_out,
               SUM(CASE WHEN {ERROR_WHERE} THEN 1 ELSE 0 END) AS errors,
               -- V2-713 R2 — A TASK THAT DIED IS COUNTED AS A FAILURE, and it is counted APART.
               -- `errors` above asks «did something raise or alert»; a worker closing with ok=false is
               -- neither: `session.py::_finish` ends it as kind='task', label='end', ok=false, and `ok`
               -- is not a bus COLUMN — it rides inside the (flat) payload. Measured on the operator's
               -- real database 2026-09-16: **30 of 30 flows containing a dead task reported errors=0**.
               -- Not «may omit the failure»: every one of them. Widening the IN above was the wrong fix —
               -- it would blend a dead worker with an infrastructure alert and the summary would still
               -- not say which happened. DISTINCT on the task id because a task can close more than once
               -- (a retry, a handoff) and a flow with one dead task is one failure, not three.
               COUNT(DISTINCT CASE WHEN {FAILED_TASK_WHERE}
                                   THEN json_extract(payload, '$.id') END) AS failed_tasks,
               SUM(CASE WHEN kind = 'flow' AND label = 'end' THEN 1 ELSE 0 END) AS ended_events,
               -- The merge marker is EXCLUDED from origin/title: it records that this flow was ABSORBED, not why it
               -- was born. Today MAX() prefers 'turno' over 'merge' alphabetically, which is luck rather than a
               -- contract, and a flow whose origin read 'merge' would carry the wrong tag wherever it is shown.
               MAX(CASE WHEN kind = 'trace' AND label != 'merge' THEN label END) AS origin,
               MAX(CASE WHEN kind = 'trace' AND label != 'merge'
                        THEN json_extract(payload, '$.text') END) AS title,
               -- WHO started it (`user` | `system`), declared by the root event (`voice/trace.py::initiator_of`).
               MAX(CASE WHEN kind = 'trace' AND label != 'merge'
                        THEN json_extract(payload, '$.initiator') END) AS initiator,
               -- WHICH flow this one was merged into, if any (`voice/trace.py::merge`). A reader needs it to show a
               -- merged pair as ONE thread instead of two: the merge machinery has existed since V2-105 but this
               -- projection never exposed the relation, so every consumer kept treating the absorbed trace as a
               -- flow of its own. Any external reader that mirrors this SQL must add the same column, or it comes
               -- out EMPTY.
               MAX(CASE WHEN kind = 'trace' AND label = 'merge'
                        THEN json_extract(payload, '$.merge_into') END) AS merge_into,
               -- WHY the ear discarded it, if this flow is a discarded intervention (`nucleo/conversation_host/
               -- turns.py::_discarded`): its `flow end` carries `discarded`. A reader counts such flows apart and
               -- never lists them as flows. The Master's mirror of this SQL carries the same column.
               MAX(CASE WHEN kind = 'flow' AND label = 'end'
                        THEN json_extract(payload, '$.discarded') END) AS discarded,
               -- R-1: a turn's flow end carries its REAL steps and the tasks it opened (`turns.py`); an old flow has
               -- neither (null), and a spawned worker is counted by its id either way.
               MAX(CASE WHEN kind = 'flow' AND label = 'end' THEN json_extract(payload, '$.steps') END) AS steps,
               MAX(CASE WHEN kind = 'flow' AND label = 'end' THEN json_extract(payload, '$.tasks') END) AS tasks,
               COUNT(DISTINCT CASE WHEN topic = 'worker.spawned'
                                   THEN json_extract(payload, '$.id') END) AS spawned,
               MAX(session_id)                    AS session_id,
               MAX(user_id)                       AS user_id
        FROM events
        WHERE {' AND '.join(where)}
        GROUP BY corr_id
        ORDER BY started_ms DESC
        LIMIT ?
        """,
        tuple(args),
    )
    for r in rows:
        r["initiator"] = _initiator(r)
    return rows


def _initiator(row: dict) -> str:
    """The flow's `initiator` as its root event declared it. A root written before the flag existed carries only
    its `origin` — also declared at birth — and gets the same derivation `begin()` applies (one table, `trace.
    USER_ORIGINS`). A flow with no root event at all has no declared stimulus: `system` (nothing he said)."""
    declared = str(row.get("initiator") or "")
    if declared in ("user", "system"):
        return declared
    from voice.trace import initiator_of
    return initiator_of(row.get("origin"))


def flow(corr_id: str, limit: int = 500, since_ms: float = 0, order: str = "asc") -> list[dict]:
    """El flujo COMPLETO en orden cronológico — la secuencia exacta de qué pasó y cuándo, que es lo que permite
    ver dónde se torció (p. ej. que se abrió el widget equivocado, y de qué frase salió).

    A flow is read from its beginning (`order="asc"`, the default: the observatory, the Master and the use cases want
    whole flows, and a long worker must not lose its start); `order="desc"` gives its newest `limit` rows, newest
    first. `since_ms` leaves out every row before that wall time — a reader that knows when its case began asks from
    there."""
    # `topic` va en la proyección a propósito: un flujo NO es solo observabilidad. Otras señales del bus
    # (`turn.completed`, `memory.updated`…) viajan con el mismo correlation id, y son parte legítima de la
    # historia del flujo — pero no traen `kind`/`label`, así que sin el topic salían como filas VACÍAS y
    # misteriosas en el visor. Un renglón que no se sabe qué es hace desconfiar de toda la tabla.
    direction = "DESC" if order == "desc" else "ASC"     # one of two words, never his text
    return _rows(
        f"""
        SELECT id, ts_ms, topic, cat, kind, label, span, ms, model, tokens_in, tokens_out, ver, payload
        FROM events WHERE corr_id = ? AND ts_ms >= ? ORDER BY id {direction} LIMIT ?
        """,
        (str(corr_id), float(since_ms or 0), int(limit)),
    )


def counts(rows: list[dict]) -> dict:
    """THE counters of a set of flows, one definition for every reader (R-1): a flow FOLDED into another (`merge_into`)
    is counted nowhere; a DISCARD (the ear's, or an event with nothing to do) is counted apart, never as a flow; what
    remains is a TURN (his: `initiator` user) or an EVENT FLOW (`event_flows`, never `events`: a session's own row count,
    merged beside); a FLOW has a real step (`steps`, or an old flow that says none); TASKS are what it spawned or opened."""
    out = {"turns": 0, "flows": 0, "tasks": 0, "event_flows": 0, "discards": 0}
    for r in rows or ():
        if r.get("merge_into"):
            continue
        if r.get("discarded"):
            out["discards"] += 1
            continue
        out["turns" if r.get("initiator") == "user" else "event_flows"] += 1
        steps = r.get("steps")
        out["flows"] += steps is None or int(steps or 0) > 0
        out["tasks"] += max(int(r.get("spawned") or 0), int(r.get("tasks") or 0))
    return out


def standing(rows: list[dict]) -> list[dict]:
    """The flows a reader lists: neither folded into another nor a discard (R-1)."""
    return [r for r in rows or () if not r.get("merge_into") and not r.get("discarded")]


def sessions(limit: int = 30, user_id: str = "") -> list[dict]:
    """Las últimas sesiones de trabajo con su forma: cuándo, cuánto duraron, cuántos flujos y eventos, tokens y
    errores. Es la vista que después permitirá comparar «cómo le fue a esta persona hoy» contra ayer."""
    where = ["session_id IS NOT NULL", "session_id != ''"]
    args: list = []
    if user_id:
        where.append("user_id = ?")
        args.append(user_id)
    args.append(int(limit))
    rows = _rows(
        f"""
        SELECT session_id,
               MAX(user_id)                       AS user_id,
               MIN(ts_ms)                         AS started_ms,
               MAX(ts_ms) - MIN(ts_ms)            AS t_ms,
               COUNT(*)                           AS events,
               SUM(COALESCE(tokens_in, 0))        AS tokens_in,
               SUM(COALESCE(tokens_out, 0))       AS tokens_out,
               SUM(CASE WHEN {ERROR_WHERE} THEN 1 ELSE 0 END) AS errors,
               MAX(CASE WHEN {REAL_ACTIVITY_WHERE} THEN ts_ms END) AS last_real_ms,
               MAX(CASE WHEN kind = 'session' AND label = 'voice.up' THEN ts_ms END) AS voice_up_ms,
               MAX(CASE WHEN kind = 'session' AND label = 'voice.down' THEN ts_ms END) AS voice_down_ms,
               -- V2-939 — WHO opened and drove the session: the `source` its start was given, and the client facts the
               -- frontend's connection stamped (`identity.note_client`). A reader classes the session (a person's
               -- browser, an automated one, a harness) from these facts; nothing here decides. Nested CASE so
               -- json_extract only ever sees a valid payload of a session row.
               MAX(CASE WHEN kind = 'session' AND label = 'start' THEN
                   CASE WHEN json_valid(payload) THEN json_extract(payload, '$.source') END END) AS source,
               MAX(CASE WHEN kind = 'session' AND label = 'client' THEN
                   CASE WHEN json_valid(payload) THEN json_extract(payload, '$.ua') END END) AS client_ua,
               MAX(CASE WHEN kind = 'session' AND label = 'client' THEN
                   CASE WHEN json_valid(payload) THEN json_extract(payload, '$.automated') END END) AS client_automated,
               MAX(CASE WHEN kind = 'session' AND label = 'client' THEN
                   CASE WHEN json_valid(payload) THEN json_extract(payload, '$.tag') END END) AS client_tag,
               -- V2-713 R2 — A TASK THAT DIED IS COUNTED AS A FAILURE, and it is counted APART.
               -- `errors` above asks «did something raise or alert»; a worker closing with ok=false is
               -- neither: `session.py::_finish` ends it as kind='task', label='end', ok=false, and `ok`
               -- is not a bus COLUMN — it rides inside the (flat) payload. Measured on the operator's
               -- real database 2026-09-16: **30 of 30 flows containing a dead task reported errors=0**.
               -- Not «may omit the failure»: every one of them. Widening the IN above was the wrong fix —
               -- it would blend a dead worker with an infrastructure alert and the summary would still
               -- not say which happened. DISTINCT on the task id because a task can close more than once
               -- (a retry, a handoff) and a flow with one dead task is one failure, not three.
               COUNT(DISTINCT CASE WHEN {FAILED_TASK_WHERE}
                                   THEN json_extract(payload, '$.id') END) AS failed_tasks
        FROM events
        WHERE {' AND '.join(where)}
        GROUP BY session_id
        ORDER BY started_ms DESC
        LIMIT ?
        """,
        tuple(args),
    )
    for r in rows:
        r.update(counts(flows(limit=FLOWS_PER_SESSION, session_id=str(r["session_id"]))))
    return rows


#: how many of a session's flows its counters read
FLOWS_PER_SESSION = 2000


def session(session_id: str) -> dict:
    """UNA sesión con su forma, para abrirla y auditarla: cuándo empezó, cuánto lleva/duró, cuántos flujos y
    eventos, tokens, errores. Devuelve `{}` si no existe — el que pregunta decide qué hacer con eso, aquí no se
    inventa una sesión vacía que parezca real."""
    r = _rows(
        f"""
        SELECT session_id,
               MAX(user_id)                       AS user_id,
               MIN(ts_ms)                         AS started_ms,
               MAX(ts_ms)                         AS last_ms,
               MAX(ts_ms) - MIN(ts_ms)            AS t_ms,
               COUNT(*)                           AS events,
               SUM(COALESCE(tokens_in, 0))        AS tokens_in,
               SUM(COALESCE(tokens_out, 0))       AS tokens_out,
               SUM(CASE WHEN {ERROR_WHERE} THEN 1 ELSE 0 END) AS errors,
               -- V2-713 R2 — A TASK THAT DIED IS COUNTED AS A FAILURE, and it is counted APART.
               -- `errors` above asks «did something raise or alert»; a worker closing with ok=false is
               -- neither: `session.py::_finish` ends it as kind='task', label='end', ok=false, and `ok`
               -- is not a bus COLUMN — it rides inside the (flat) payload. Measured on the operator's
               -- real database 2026-09-16: **30 of 30 flows containing a dead task reported errors=0**.
               -- Not «may omit the failure»: every one of them. Widening the IN above was the wrong fix —
               -- it would blend a dead worker with an infrastructure alert and the summary would still
               -- not say which happened. DISTINCT on the task id because a task can close more than once
               -- (a retry, a handoff) and a flow with one dead task is one failure, not three.
               COUNT(DISTINCT CASE WHEN {FAILED_TASK_WHERE}
                                   THEN json_extract(payload, '$.id') END) AS failed_tasks,
               GROUP_CONCAT(DISTINCT cat)         AS families,
               MAX(ver)                           AS ver
        FROM events WHERE session_id = ?
        """,
        (str(session_id),),
    )
    row = r[0] if r else {}
    if row and row.get("events"):
        row.update(counts(flows(limit=FLOWS_PER_SESSION, session_id=str(session_id))))
    return row if row and row.get("events") else {}


#: How far back `session_at` looks for the session a moment belongs to. A turn is written seconds after the events
#: of its own flow; anything older than this is another sitting, and naming it would be a guess.
SESSION_AT_LOOKBACK_S = 1800.0


def faults(session_id: str = "", corr_id: str = "", limit: int = 500) -> list[dict]:
    """Every row the summaries count, in order, with its flow (V2-852 T16): `fault` is `error` (an `error`/`alert`
    event) or `failed_task` (a task that closed with ok=false, its `task_id` named). `corr_id` is null for a fault
    raised outside any flow (a health alert, a background loop) — the reader shows those under «no flow», never
    drops them. Same predicates as the counters (`ERROR_WHERE`, `FAILED_TASK_WHERE`); a task that closed failed
    twice is listed twice and counted once, as the counter's DISTINCT says."""
    where, args = [f"(({ERROR_WHERE}) OR ({FAILED_TASK_WHERE}))"], []
    if session_id:
        where.append("session_id = ?")
        args.append(str(session_id))
    if corr_id:
        where.append("corr_id = ?")
        args.append(str(corr_id))
    args.append(int(limit))
    rows = _rows(
        f"""
        SELECT id, ts_ms, corr_id, kind, label, cat,
               CASE WHEN {FAILED_TASK_WHERE} THEN 'failed_task' ELSE 'error' END AS fault,
               CASE WHEN {FAILED_TASK_WHERE} THEN json_extract(payload, '$.id') END AS task_id,
               json_extract(payload, '$.text') AS text
        FROM events WHERE {' AND '.join(where)} ORDER BY id ASC LIMIT ?
        """,
        tuple(args),
    )
    for r in rows:
        r["text"] = str(r.get("text") or "")[:300]
    return rows


def session_at(ts_s: float) -> str:
    """The work session that was open at `ts_s` (epoch seconds): the session of the latest event at or before
    that moment, within `SESSION_AT_LOOKBACK_S`. '' when the log has nothing there — unknown, never guessed.

    For the conversation record (V2-803 T-01): a `conv` row carries the turn and its time but not the session,
    and the session is what lets «yesterday's session at 23:40» be said and audited."""
    hi = float(ts_s) * 1000.0
    r = _rows(
        "SELECT session_id FROM events WHERE ts_ms <= ? AND ts_ms >= ? "
        "AND session_id IS NOT NULL AND session_id != '' ORDER BY ts_ms DESC LIMIT 1",
        (hi, hi - SESSION_AT_LOOKBACK_S * 1000.0),
    )
    return str(r[0]["session_id"]) if r else ""


def events(session_id: str = "", corr_id: str = "", since_id: int = 0, limit: int = 500,
           tail: bool = False) -> list[dict]:
    """Los eventos EN CRUDO y en orden, con su payload completo — el material de la auditoría (2026-08-10).

    `since_id` es lo que hace posible **seguir una sesión viva sin repetirse**: el que lee guarda el último `id`
    que vio y pide lo que haya después. Es un cursor sobre una clave monótona (`AUTOINCREMENT`), no una ventana
    de tiempo: ni pierde eventos que lleguen con el mismo milisegundo ni los cuenta dos veces.

    El `payload` va TAL CUAL (JSON crudo, sin tocar): ahí viven la evidencia y los campos que el resto de la
    proyección no sube a columnas. Quien audita necesita el original, no un resumen nuestro."""
    where, args = ["topic = 'observer'"], []
    if session_id:
        where.append("session_id = ?")
        args.append(str(session_id))
    if corr_id:
        where.append("corr_id = ?")
        args.append(str(corr_id))
    if since_id:
        where.append("id > ?")
        args.append(int(since_id))
    args.append(int(limit))
    # `tail` (V2-760): the LAST `limit` events, still returned in order. Without it a capped read is the
    # FIRST `limit` — right for a cursor that walks forward, wrong for «what just happened». Measured
    # 2026-09-24: in a 2 min 18 s session of 621 events, every feedback report carried 12:26:54-12:27:33 —
    # the first 39 seconds — so a report sent at the end never included the failure it was about.
    order = "DESC" if tail else "ASC"
    rows = _rows(
        f"""
        SELECT id, ts_ms, topic, corr_id, session_id, user_id, cat, kind, label, span, ms, model,
               tokens_in, tokens_out, ver, payload
        FROM events WHERE {' AND '.join(where)} ORDER BY id {order} LIMIT ?
        """,
        tuple(args),
    )
    return list(reversed(rows)) if tail else rows


def stats() -> dict:
    """Cobertura del propio sistema: cuántos eventos llevan ya cada eje. Sirve para detectar un hueco (una pieza
    que emite sin correlation id) en vez de descubrirlo cuando falte el dato al analizar.

    Acotado a `topic='observer'`: la tabla guarda TODO el bus, y las señales internas (`memory.updated`,
    `connector.status`) no son eventos de observabilidad — no llevan familia, ni sesión, ni flujo, y contarlas
    hundía la cobertura con un problema inexistente. `with_corr` bajo SÍ es normal: solo tienen flujo los eventos
    que nacen de un estímulo; los de arranque y los de fondo no vienen de ninguno."""
    r = _rows(
        """
        SELECT COUNT(*)                                                        AS events,
               SUM(CASE WHEN corr_id    IS NOT NULL AND corr_id    != '' THEN 1 ELSE 0 END) AS with_corr,
               SUM(CASE WHEN session_id IS NOT NULL AND session_id != '' THEN 1 ELSE 0 END) AS with_session,
               SUM(CASE WHEN user_id    IS NOT NULL AND user_id    != '' THEN 1 ELSE 0 END) AS with_user,
               COUNT(DISTINCT corr_id)                                         AS flows,
               COUNT(DISTINCT session_id)                                      AS sessions
        FROM events WHERE topic = 'observer'
        """,
        (),
    )
    return r[0] if r else {}


def shadow(kind: str = "", limit: int = 200, days: float = 7.0) -> dict:
    """WHAT A SHADOW MECHANISM WOULD HAVE DONE, with its rules broken out (V2-711 T1.4).

    The mechanisms in this engine that run in SHADOW — they decide, they log, and they change nothing:
    the canvas arbiter (V2-653 F0, `kind="arbiter"`) and, from T1.3, the browser's consequence-side click signal
    (`kind="gate_shadow"`); `wake` rows are the retired errand turn's, still read in old records.

    None of them had a reader. That is not a phase, it is a function that runs and is thrown away: the
    arbiter's own promotion gate is declared as «ZERO false vetoes over his real sessions, audited from the
    shadow verdicts», and there was no way to evaluate the condition. This is that way — read-only, over the
    events the bus already writes, grouped by the `rule` each verdict names, because «how many» is the
    question and «which rule fired them» is the one that follows it.
    """
    import time as _t
    since = (_t.time() - float(days) * 86400.0) * 1000.0
    kinds = [k.strip() for k in str(kind or "").split(",") if k.strip()] or ["arbiter", "gate_shadow", "wake", "owner"]
    marks = ", ".join("?" for _ in kinds)
    rows = _rows(
        f"""SELECT kind, payload, ts_ms FROM events
            WHERE kind IN ({marks}) AND ts_ms >= ?
            ORDER BY ts_ms DESC LIMIT ?""",
        (*kinds, since, int(max(1, min(limit, 2000)))))
    import json as _json
    by_rule: dict[str, dict] = {}
    out = []
    for r in rows:
        try:
            p = _json.loads(r.get("payload") or "{}")
        except Exception:  # noqa: BLE001
            p = {}
        extra = p.get("extra") if isinstance(p.get("extra"), dict) else {}
        rule = str(extra.get("rule") or p.get("rule") or "—")
        # `allow` is the arbiter's vocabulary; a gate_shadow row is a WOULD-HAVE-STOPPED by construction.
        allow = extra.get("allow", p.get("allow"))
        vetoed = (allow is False) or (r.get("kind") == "gate_shadow")
        slot = by_rule.setdefault(rule, {"rule": rule, "n": 0, "would_have_stopped": 0})
        slot["n"] += 1
        slot["would_have_stopped"] += 1 if vetoed else 0
        out.append({"kind": r.get("kind"), "rule": rule, "ts_ms": r.get("ts_ms"),
                    "would_have_stopped": vetoed, "text": str(p.get("text") or "")[:200]})
    return {
        "kinds": kinds, "days": days, "n": len(out),
        # ⚠️ NOT a reassuring zero over nothing: a window with no verdicts says so, because «the gate never
        # fired» and «the gate never ran» look identical from a count and mean opposite things.
        "measured": bool(out),
        "would_have_stopped": sum(1 for r in out if r["would_have_stopped"]),
        "by_rule": sorted(by_rule.values(), key=lambda d: -d["n"]),
        "recent": out[:50],
    }
