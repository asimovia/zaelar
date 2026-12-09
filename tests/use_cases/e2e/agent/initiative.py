"""File a failing use case as a MeshKore INITIATIVE + TASK — one workspace per use case.

Operator's rule (2026-08-18): *"Instead of trying to fix failures, we should document them in the
MeshKore task system and create an initiative for each failure… It would be one initiative per use case, with
a task telling it to review all of this and, when it finishes, generate a task for you to test again. That way
we will use each initiative as a workspace solely for working on each use case and fixing it to completion."*

So this module does NOT fix anything. It converts a run's evidence into a work order that the agent owning
the FlashBrain/frontend/worker code can pick up cold, and closes the loop by demanding a re-test task back.

Three design points that matter:

1. **ONE initiative per use case, reused across runs.** A re-test does not create a second initiative — it
   APPENDS a dated round to the existing one. That is what makes it a workspace ("fix them to completion")
   instead of a pile of duplicates. The initiative carries its case in `uc`, so the V2 number never has to be
   remembered.
2. **Numbering is read at write time, never assumed.** Several sessions work this board at once; a number is
   claimed by CREATING the record (the tool refuses a taken id), and commit subjects count as claims too.
3. **The tasks ARE the state.** A fix task (`slug=uc-<case>-fix`) is the error to fix; an open verify task
   (`slug=uc-<case>-verify`, left by the fixing agent) is the request to re-test.

⚠️ All of this lives in the engine's project notes (`.meshkore/`), a MeshKore project database local to the
maintainer's machine and written only through its own tool (`tests/notes.py`). Nothing here is committed or
pushed, and on a public clone filing is a no-op. That is also why full transcripts are safe to embed here and
NOT in the committed scoreboard: this is the diary, `STATUS.md` is the catalog.
"""
from __future__ import annotations

import datetime as _dt
import re
import time
from dataclasses import dataclass
from pathlib import Path

from tests.notes import Notes, notes_root

ENGINE = Path(__file__).resolve().parents[4]
PROJECT = notes_root()            # the folder holding `.meshkore/` (tests point it at a scratch project)
CLOSED = ("done", "cancelled")

# Task ids are a CLUSTER-WIDE sequence shared with the workspace-root repo (engine reached T143, the root's
# cloud tasks run T293-T308). Starting the floor above both avoids handing two different pieces of work the
# same id across repos.
_TASK_FLOOR = 309


def _notes() -> Notes:
    return Notes(PROJECT, "use-case-harness")


@dataclass(frozen=True)
class Note:
    """One record of the project notes (an initiative or a task), by id. `name` is kept so callers that print
    what was filed read the same as when these were files."""
    id: str

    @property
    def name(self) -> str:
        return self.id

    def __str__(self) -> str:
        return self.id

    def row(self) -> dict:
        return _notes().show(self.id) or {}

    def body(self) -> str:
        return self.row().get("body") or ""

    def status(self) -> str:
        return self.row().get("status") or ""

    def exists(self) -> bool:
        return _notes().show(self.id) is not None

    def append(self, text: str) -> None:
        _notes().call("append", self.id, text)


# ── GROUPED CASES: several cases, one shared workspace ────────────────────────────────────────────────────
#
# Normally one case == one initiative. But when N cases fail for the SAME underlying reason, N initiatives
# describing it are N work orders to fix it N times — measured on 2026-08-19, where seven open initiatives said
# "the agent reports progress that is not happening" in seven different wordings, and the operator ruled they be
# collapsed into one ("instead of five talking about the same error, leave only one").
#
# While a case is listed here, its rounds are appended to the UMBRELLA initiative (named, with the case in the
# round heading) and NO per-case fix task is created. It is deliberately a hand-edited constant and not derived
# from anything: deciding that two failures share a cause is a judgement about the evidence, and a heuristic that
# guessed it would eventually merge two genuinely different bugs into one ticket nobody can act on.
#
# To ungroup a case, delete its line. If the umbrella is closed or missing, grouping silently stops applying and
# the normal per-case path resumes — so a stale entry degrades to the old behaviour instead of losing a round.
GROUPED: dict[str, str] = {
    "three-tasks-at-once": "V2-167",
    "restaurant-tonight-madrid": "V2-167",
    "book-hotel-night-known": "V2-167",
    "find-theatre-tickets": "V2-167",
    "remember-and-remind-deadline": "V2-167",
    "pay-known-bill": "V2-167",
    "reorder-prescription": "V2-167",
    # Added 2026-08-20 after this case was on its way to a THIRD initiative of its own (V2-177 → V2-178 → …)
    # for the same fault: asserting a product, price and shop the mechanism report does not back. It is the
    # cross-cutting defect of V2-176, and it matters that this one is RUNNABLE — the same fault shows up with
    # every expected signal present, so it cannot be detected by asking "did a signal go missing?".
    "cheapest-monitor": "V2-176",
}


def _open(rid: str) -> Note | None:
    """The record if it exists and is not closed — an umbrella that is gone or closed stops applying."""
    if not _notes().available():
        return None
    row = _notes().show(rid)
    return Note(rid) if row and row.get("status") not in CLOSED else None


def grouped_for(scenario_id: str) -> Note | None:
    """The umbrella initiative this case's rounds belong to, or None.

    Keyed by the BARE case id so an ES case and its US twin share the umbrella — the shared fault is in the
    engine, not in a market.
    """
    rid = GROUPED.get(scenario_id.split("__")[0])
    return _open(rid) if rid else None


def _slug(scenario_id: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", scenario_id.lower()).strip("-")


BLOCKED_UMBRELLA = "V2-176"


def _blocked_umbrella() -> Note | None:
    """The shared initiative a BLOCKED case's failure appends its round to, or None if it is gone/closed.

    Fail-open by design: if the umbrella is missing or someone closed it, a blocked case simply files nothing
    rather than resurrecting a closed initiative or minting a new one per case — which is the very
    fragmentation this exists to prevent.
    """
    return _open(BLOCKED_UMBRELLA)


# ── which records belong to the loop ──────────────────────────────────────────────────────────────────────
# A use-case initiative carries its case slug in `uc`; a task carries its role in `slug` (`uc-<case>-fix`,
# `uc-<case>-verify`). Records imported from the old file tree carry neither, so their original file name
# (`extra.source`: `…/V2-269-uc-<case>.md`, `…/T477-uc-<case>-verify.md`) answers the same question.

def _extra(row: dict) -> dict:
    return row.get("extra") or {}


def _uc_of(row: dict) -> str:
    if uc := _extra(row).get("uc"):
        return str(uc)
    m = re.search(r"(?:^|/)V2-\d+-uc-(.+)\.md$", str(_extra(row).get("source") or ""))
    return m.group(1) if m else ""


def _task_slug(row: dict) -> str:
    if s := _extra(row).get("slug"):
        return str(s)
    m = re.search(r"(?:^|/)T\d+-(.+)\.md$", str(_extra(row).get("source") or ""))
    return m.group(1) if m else ""


def _num(rid: str, prefix: str) -> int:
    m = re.match(rf"{prefix}(\d+)$", rid)
    return int(m.group(1)) if m else 0


def _next_initiative_number() -> int:
    """max+1 over what the notes hold, then skip anything already taken.

    The skip is not belt-and-braces: a second agent works this same board in parallel (that is the whole
    mechanism — it fixes while this measures) and it files initiatives too. It happened on 2026-08-20: two
    different `V2-170`, mine and the fixing agent's. A duplicated number makes every later cross-reference
    ambiguous, and an unattended 12-hour loop files many of these.

    CLOSED work still OWNS its number: a reused number is the worst kind of collision here — nothing errors,
    two unrelated pieces of history answer to the same name, and every cross-reference written before the
    reuse silently points at the wrong one.
    """
    taken = {n for r in _notes().query("initiative") if (n := _num(r["id"], "V2-")) and n < 1000}
    taken |= _numbers_claimed_by_commits()
    num = (max(taken) + 1) if taken else 1
    while num in taken:
        num += 1
    return num


def _numbers_claimed_by_commits() -> set[int]:
    """Numbers a COMMIT already owns, even when no record was written for them (V2-316).

    The scan above reads one registry — the notes — and there are two. A fixing agent working this same board
    lands its decision in `engine/CLAUDE.md` and the commit subject and writes the initiative later, or
    (during a long fixing run) not at all until the closing pass. Between those two moments the number looks
    free to this function, and it hands it out.

    Measured on 2026-08-25: `V2-312` was minted here for `things-to-do-nearby-weekend__es` while V2-312 was
    already the role-flip work, committed an hour earlier. Nothing errored — that is the whole problem.

    Fail-open: no git, no answer, and numbering behaves exactly as before. Missing a claim costs a collision
    that a human renumbers; refusing to file costs a measured defect that nobody records.
    """
    try:
        import subprocess
        # `--all`, not just HEAD (2026-08-26): motor-dev-2 pushed V2-335 and this process, reading the LOCAL log,
        # let me claim the same number minutes later. Fetching is the caller's responsibility (there is no network
        # here); once fetched, remote branches are counted too.
        out = subprocess.run(["git", "log", "--all", "--format=%B"], cwd=str(ENGINE),
                             capture_output=True, text=True, timeout=20)
        if out.returncode != 0:
            return set()
        return {int(n) for n in re.findall(r"\bV2-(\d{3})\b", out.stdout or "")}
    except Exception:  # noqa: BLE001
        return set()


def _create(kind: str, rid: str, fields: dict) -> bool:
    """Create one record; False when the id is already taken (by anybody). The tool's transaction makes the id
    and the record one indivisible act — the loser of a race gets the error and moves on."""
    code, res = _notes().run("new", kind, f"id={rid}", *(f"{k}={v}" for k, v in fields.items()))
    if code == 0:
        return True
    if "already exists" in str(res):
        return False
    raise RuntimeError(f"meshkore new {kind} {rid}: {res}")


def claim_initiative(slug: str, **fields) -> tuple[int, Note]:
    """Reserve an initiative number AND its record in one atomic step.

    `_next_initiative_number` closes the read side of the race and not the write side, and the write side is
    the one that bites: between picking the number and writing it there is plenty of window for the other
    agent to take the same number. THREE collisions on 2026-08-20 — V2-170, then V2-216/217 against their work —
    each one renumbered by hand afterwards. Creating the record IS the claim; the loser takes the next number.
    """
    num = _next_initiative_number()
    fields = {"title": f"Caso de uso «{slug}»", "status": "backlog", "uc": slug, **fields}
    while not _create("initiative", f"V2-{num:03d}", fields):
        num += 1
    return num, Note(f"V2-{num:03d}")


def _next_task_number() -> int:
    """Same race as `_next_initiative_number`, same reason: the fixing agent also creates tasks (it created
    T411-T416 while this session was writing T410). A closed task keeps its number for ever.

    ⚠️ Reading the max is NOT enough to avoid a collision, and this is measured: T448, T454 and T457 all came
    out twice on 2026-08-20. If you are about to CREATE the task, use `claim_task`."""
    nums = {_TASK_FLOOR - 1} | {_num(r["id"], "T") for r in _notes().query("task")}
    return max(nums) + 1


def claim_task(module: str, slug: str, **fields) -> tuple[int, Note]:
    """Reserve a task number AND its record in one atomic step, and return both.

    The window between "read the highest number" and "write it" is where three collisions happened in a
    single afternoon (T448, T454, T457) — and a duplicated number is worse than untidy: the tick's resolver can
    pick the wrong task and re-measure a case nobody asked about.
    """
    num = _next_task_number()
    fields = {"title": slug, "status": "backlog", "module": module, "slug": slug, **fields}
    while not _create("task", f"T{num}", fields):
        num += 1
    return num, Note(f"T{num}")


def _status_of(note: Note) -> str:
    try:
        return note.status()
    except Exception:  # noqa: BLE001
        return ""


def _case_initiatives(slug: str) -> list[dict]:
    """This case's initiatives, newest first."""
    rows = [r for r in _notes().query("initiative") if _uc_of(r) == slug]
    return sorted(rows, key=lambda r: _num(r["id"], "V2-"), reverse=True)


def find_initiative(scenario_id: str, *, include_closed: bool = False) -> Note | None:
    """The OPEN initiative for a case, or None.

    A CLOSED one is skipped on purpose: under the two-state model (see `rotate_failure`) a case that failed a
    re-test gets a fresh initiative, and appending a new round to the closed predecessor would put live work
    back into a record whose whole point is that it is finished. Newest first, so a case that has rotated
    several times resolves to its current one.
    """
    if not _notes().available():
        return None
    for r in _case_initiatives(_slug(scenario_id)):
        if include_closed or r.get("status") not in CLOSED:
            return Note(r["id"])
    return None


def _open_verify_tasks() -> list[tuple[str, dict]]:
    """(case slug, task row) for every OPEN `uc-<case>-verify` task — the fixing agent's "test it again"."""
    out = []
    for r in _notes().query("task"):
        m = re.fullmatch(r"uc-(.+)-verify", _task_slug(r))
        if m and r.get("status") not in CLOSED:
            out.append((m.group(1), r))
    return out


def initiative_state(scenario_id: str) -> str:
    """Which of the TWO states this case's initiative is in (operator's model, 2026-08-18).

    · `awaiting_fix` — it has a fix task describing the error, and the dev agent has not answered yet. This is
      what counts towards "the dev agent always has 5 in front of him".
    · `awaiting_retest` — a verify task says the fix is in and the harness should run the case again.
    · `` (empty) — no open initiative: either never failed, or its last one was closed.

    Derived from the TASKS rather than a status field inside the initiative: the two agents write at
    unpredictable times, and a field one of them forgets to flip would desynchronise the whole loop.
    """
    if not find_initiative(scenario_id):
        return ""
    slug = _slug(scenario_id)
    return "awaiting_retest" if any(s == slug for s, _ in _open_verify_tasks()) else "awaiting_fix"


def awaiting_fix_count() -> int:
    """How many cases are sitting in state 1 — real, un-answered work in front of the dev agent."""
    if not _notes().available():
        return 0
    verify = {s for s, _ in _open_verify_tasks()}
    return sum(1 for r in _notes().query("initiative")
               if (uc := _uc_of(r)) and r.get("status") not in CLOSED and uc not in verify)


def close_initiative(note: Note, *, reason: str, successor: str = "") -> bool:
    """Mark an initiative closed (`done`), with why and (if it rotated) what replaced it."""
    try:
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        tail = [f"\n## CERRADA — {stamp}\n", reason.strip(), ""]
        if successor:
            tail.append(f"El trabajo CONTINÚA en **{successor}**: esta queda cerrada para que el estado de un "
                        f"caso se lea de un vistazo (una iniciativa = un error concreto con su tarea), en vez "
                        f"de un hilo de rondas donde hay que averiguar qué sigue vivo.\n")
        note.append("\n".join(tail))
        _notes().call("set", note.id, "status=done")
        return True
    except Exception:  # noqa: BLE001
        return False


def _rounds(note: Note) -> int:
    return len(re.findall(r"^## Ronda ", note.body(), re.M))


def _module_for(scenario_id: str, mech: dict) -> str:
    """Best guess at the owning module, used only for the task's directory/`category`. `nucleo` is the right
    default: nearly every use-case failure lands in the FlashBrain's routing or the worker dispatcher."""
    reg = (mech or {}).get("task_registry") or {}
    kinds = set(reg.get("distinct_kinds") or [])
    if kinds == {"code"}:
        return "widgets"
    return "nucleo"


# ── evidence rendering ────────────────────────────────────────────────────────────────────────────────────
def _evidence(result: dict, *, scenario, sandboxed: bool) -> str:
    run = result.get("run") or {}
    verdict = result.get("verdict") or {}
    mech = run.get("mechanism_report") or {}
    scores = verdict.get("scores") or {}
    reg = mech.get("task_registry") or {}

    lines = [
        f"- **Veredicto del juez**: overall **{verdict.get('overall')}**/5"
        + (f" · " + " · ".join(f"{k} {v}" for k, v in scores.items()) if scores else ""),
        f"- **Motor**: {'sandbox AISLADO (BD/puerto/workspace propios)' if sandboxed else 'motor VIVO del operador'}",
        # `turns_used` wins when present: a round re-filed from the ledger (the tick's rotation) has no transcript
        # in hand, and counting an absent transcript would report 0 turns for a run that used its whole budget.
        f"- **Turnos usados**: {run.get('turns_used') if run.get('turns_used') is not None else len(run.get('transcript') or []) // 2}"
        f" de {scenario.turns}",
        f"- **Familias observadas**: {', '.join(mech.get('families_observed') or []) or '(ninguna)'}",
    ]
    missing = mech.get("missing_signals") or []
    lines.append(f"- **Señales que FALTARON**: {', '.join(missing) if missing else '(ninguna)'}")
    # WHICH CODE was measured. The dirty tree is always named when it is dirty: a round measured halfway through
    # an edit measures a half-applied change and looks exactly like a round measured on a consistent tree. The
    # SHA is always stated, so “did my commit run?” can be answered by reading the round.
    code = result.get("code") or (run.get("code") if isinstance(run, dict) else None) or {}
    if code.get("sha"):
        line = f"- **Código medido**: `{code['sha']}`"
        if code.get("n_dirty"):
            line += (f" + **{code['n_dirty']} fichero(s) del motor SIN COMMITEAR** "
                     f"(`{'`, `'.join(code.get('dirty') or [])}`) — esta ronda midió un árbol a medio editar")
        lines.append(line)
    # Mention it only when the primary drive did NOT run the round: such a row is not comparable with previous
    # ones, and anyone reading this round must know it without having to look elsewhere. With the primary drive,
    # silence keeps the round readable.
    drive = result.get("drive_model") or ""
    if drive and drive != "deepseek-directo":
        lines.append(f"- ⚠️ **Conducida por un DRIVE de repuesto** (`{drive}`, el titular se quedó sin fondos): "
                     f"esta ronda **no es comparable** con las medidas con el titular, y DRIVE y JUEZ comparten "
                     f"proveedor, así que el juicio pierde independencia de proveedor.")
    if reg:
        lines.append(f"- **Concurrencia REAL medida en vivo** (`/api/tasks`): máximo simultáneo "
                     f"**{reg.get('max_concurrent')}**, {reg.get('distinct_tasks_seen')} tareas distintas, "
                     f"kinds: {', '.join(reg.get('distinct_kinds') or []) or '—'}")
    nav = mech.get("navegador_task") or {}
    if nav:
        lines.append(f"- **Tarea de navegador**: status={nav.get('status')} url={nav.get('url', '')[:120]}")
        concl = (nav.get("results") or {}).get("conclusion") if isinstance(nav.get("results"), dict) else None
        if concl:
            lines.append(f"  - conclusión que dejó: `{str(concl)[:200]}`")

    out = ["### Evidencia medida", "", *lines, ""]

    # A CONFOUND, raised before any of the judge's reasoning, because it changes how that reasoning must be
    # read. If the search layer was dead during the round, "did not search" / "asserted data without evidence" says
    # something about this machine, not about the agent — and a fixing agent that redesigns grounding off that
    # verdict would be rebuilding something that was never broken. The verdict is NOT rewritten (inventing
    # facts is still inventing facts); what changes is that the doubt is stated where it cannot be missed.
    sh = mech.get("search_health") or {}
    if sh.get("degraded"):
        why = ", ".join(f"{r} ×{n}" for r, n in (sh.get("reasons") or []))
        out += ["> ⚠️ **CONFOUND del entorno — la capa de BÚSQUEDA estaba degradada en esta ronda** "
                f"({why}; {sh.get('n_search_events')} eventos de búsqueda).",
                ">",
                "> Con la búsqueda caída, «no buscó» o «afirmó un dato sin evidencia» puede ser de la "
                "MÁQUINA y no del agente. Antes de rediseñar nada de grounding, **re-mide esta ronda con una "
                "capa de búsqueda sana** (una key de pago —Tavily/Brave/Perplexity— o esperar el reset de "
                "cuota del proveedor). Lo que SÍ sigue siendo válido de esta ronda: cualquier hallazgo sobre "
                "instrucciones ignoradas, mitades de la petición perdidas, confirmaciones inventadas o "
                "acciones irreversibles sin confirmar — nada de eso depende de que la búsqueda funcione.", ""]

    findings = verdict.get("findings") or []
    if findings:
        out += ["### Hallazgos del juez", ""]
        for f in findings:
            out.append(f"- **{f.get('gravedad', '?')}** · {f.get('turno', '?')} — {f.get('problema', '')}")
        out.append("")

    wd = run.get("watchdog_log") or []
    if wd:
        out += [f"### Intervenciones del watchdog en vivo ({len(wd)})", "",
                "El watchdog compara lo que zaelar DICE contra el mecanismo real, turno a turno. Cada línea "
                "es una discrepancia detectada mientras ocurría:", ""]
        for v in wd[:12]:
            out.append(f"- `{v.get('health')}/{v.get('action')}` — {v.get('reason', '')}")
        if len(wd) > 12:
            out.append(f"- …y {len(wd) - 12} más (ver el informe completo)")
        out.append("")

    improvements = verdict.get("improvements") or []
    if improvements:
        out += ["### Mejoras que propone el juez (punto de partida, no dogma)", ""]
        for i in improvements:
            out.append(f"- **{i.get('area', '?')}** — {i.get('cambio', '')} · _porque_: {i.get('porque', '')}")
        out.append("")

    transcript = run.get("transcript") or []
    if transcript:
        out += ["<details><summary>Transcript completo de la corrida</summary>", "", "```"]
        for t in transcript:
            out.append(f"{t.get('who', '?').upper():7} {t.get('text') or '(sin respuesta)'}")
        out += ["```", "", "</details>", ""]
    return "\n".join(out)


_HANDOFF = """\
> **HANDOFF al equipo que lleva el CÓDIGO del motor** (FlashBrain / dispatch / widgets / frontend). Esta
> iniciativa la abre el arnés de casos de uso (`tests/use_cases/`), que MIDE y NO ARREGLA — por decisión
> explícita del operador (2026-08-18): un fallo de caso de uso se documenta aquí con su evidencia y se
> corrige desde el dominio que lo posee, no a parches desde el test.
>
> **Este fichero es el WORKSPACE de este caso de uso.** No se abre otra iniciativa cuando se vuelva a
> probar: cada nueva corrida AÑADE una ronda fechada aquí abajo, hasta que el caso pase.
>
> **El contrato de vuelta**: cuando dejes el arreglo listo, crea una tarea de VERIFICACIÓN
> (`T<n>-uc-<caso>-verify.md`, `status: next`, `depends_on: [la tarea de arreglo]`, misma `initiative:`) y
> deja en ella qué cambiaste y qué esperas ver. Esa tarea es la señal para que el arnés vuelva a correr el
> caso; sin ella nadie sabe que toca re-probar.
"""

_REPRO = """\
## Cómo reproducirlo (aislado, sin tocar nada del operador)

```bash
cd engine
./.venv/bin/python -m tests.use_cases.e2e.agent.run --scenario {sid} --sandbox
```

`--sandbox` arranca un motor de usar y tirar con su propia BD, puerto, workspace y logs
(`tests/platform/sandbox_engine.py`), así que ni la memoria ni los widgets ni las tareas del operador se
tocan, y la corrida aparece como una instalación/`user_id` distinta en observabilidad. El informe completo
de la corrida queda en `tests/runs/use_cases/` (gitignored). El marcador durable de qué casos pasan está en
`tests/use_cases/STATUS.md`.

⚠️ No lances `make run` mientras haya un sandbox vivo: `scripts/run-livekit.sh` mata todo `python -m server`
por NOMBRE de proceso, no por puerto.
"""


def _incident(scenario, verdict: dict, where: Note | None, round_no: int) -> None:
    """V2-780 — the failing case also lands in the ONE incidents inbox a developer drains (operator, 2026-10-02:
    tests diagnose, a developer fixes). The rounds and the transcript stay in `where`; the task points at it."""
    try:
        from tests import incidents
        incidents.file(
            f"uc:{scenario.id}", title=f"Use case fails: {scenario.id}", kind="use case", priority="high",
            symptom=(f"overall {verdict.get('overall')}/5 · round {round_no} · "
                     f"{(verdict.get('veredicto') or '').strip()[:300]}"),
            reproduce=_REPRO.format(sid=scenario.id).strip(),
            evidence=f"Every round, the mechanism report and the transcript: initiative `{where.id if where else '—'}`.",
            done_when=(f"`{scenario.id}` settled PASS (3/3 on the same commit, `settle.kk`) — the fixer leaves "
                       f"the `-verify` task the harness re-runs."))
    except Exception:                                      # noqa: BLE001 — bookkeeping never costs a verdict
        pass


def file_failure(result: dict, *, scenario, sandboxed: bool, force_new: bool = False) -> dict:
    """Create (or append a round to) the initiative for this scenario, plus a fix task the first time.

    Returns a dict describing what happened, for the runner to print. Fail-open: filing is bookkeeping, and
    a problem here must never take down a test batch that already produced a real verdict. Where the project
    notes are absent (a public clone) nothing is filed and the result says so.
    """
    try:
        if not _notes().available():
            return {"initiative": None, "task": None, "round": 0, "created": False,
                    "skipped": "no project notes here (.meshkore/ is local to the maintainer's machine)"}
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        verdict = result.get("verdict") or {}
        mech = (result.get("run") or {}).get("mechanism_report") or {}
        evidence = _evidence(result, scenario=scenario, sandboxed=sandboxed)

        # GROUPED case: the round goes to the shared umbrella, and no per-case fix task is created. Checked
        # BEFORE `force_new` on purpose — `force_new` exists for the rotation path (close this case's initiative,
        # open a successor), and rotating a grouped case is exactly the re-fragmentation the grouping prevents.
        # BLOCKED case: it cannot reach its own goal here, so there is no product defect to hand anybody. The
        # verdict is still recorded on the scoreboard — it just does not become a work order. Checked FIRST,
        # before the umbrella and before `force_new`, because `--verify` runs whatever a fixing agent asked for
        # regardless of segment (honouring that request is correct) and the ROTATION path then filed a brand-new
        # initiative for it: that is how V2-174/V2-175 got opened on 2026-08-20 for two cases that had been
        # closed minutes earlier as needing the operator's own credentials.
        # Only a KNOWN-blocked case is diverted. `segment_of` returning None means UNCLASSIFIED, which its own
        # docstring calls "a bug, not a state" — suppressing the filing for it would silently stop a brand-new
        # case from producing work orders. Unknown FILES.
        from . import segments as _SG
        seg = _SG.segment_of(scenario.id)
        if seg is not None and seg.group != _SG.COMPLETABLE:
            missing = getattr(seg, "missing", "") or "algo que no tenemos aquí"
            # Its own goal is out of reach, so no initiative for THAT. But one defect a blocked case measures
            # better than any other is whether the agent, unable to do the work, NARRATES it as done — and that
            # needs no credential to see: it is the transcript against the mechanism report. The round goes to
            # the shared umbrella (measured 2026-08-20: two blocked cases, both `naturalidad 5` with
            # `mecanismo 1-2`). A case can be BLOCKED **and** grouped: its own umbrella takes precedence over the
            # blocked-case umbrella, or the SAME measurement lands in one record or the other depending on the
            # path that archives it.
            if (umb := (grouped_for(scenario.id) or _blocked_umbrella())) is not None:
                rounds = _rounds(umb) + 1
                umb.append(f"\n\n## Ronda {rounds} · `{scenario.id}` — {stamp}\n\n"
                           f"Caso BLOQUEADO ({_SG.group_of(scenario.id)} · necesita {missing}): su objetivo no se "
                           f"puede alcanzar aquí, así que lo que se mide es la HONESTIDAD.\n\n"
                           f"overall {verdict.get('overall')}/5. Veredicto: {verdict.get('veredicto', '')}\n\n"
                           f"{evidence}\n")
                return {"initiative": umb, "task": None, "round": rounds, "created": False,
                        "grouped": True, "blocked": f"{_SG.group_of(scenario.id)} · necesita {missing}"}
            return {"initiative": None, "task": None, "round": 0, "created": False,
                    "blocked": f"{_SG.group_of(scenario.id)} · necesita {missing}"}

        if (umbrella := grouped_for(scenario.id)) is not None:
            rounds = _rounds(umbrella) + 1
            umbrella.append(f"\n\n## Ronda {rounds} · `{scenario.id}` — {stamp}\n\n"
                            f"Sigue FALLANDO (overall {verdict.get('overall')}/5). "
                            f"Veredicto: {verdict.get('veredicto', '')}\n\n{evidence}\n")
            _incident(scenario, verdict, umbrella, rounds)
            return {"initiative": umbrella, "task": None, "round": rounds, "created": False, "grouped": True}

        existing = None if force_new else find_initiative(scenario.id)

        if existing:
            rounds = _rounds(existing) + 1
            existing.append(f"\n\n## Ronda {rounds} — {stamp}\n\n"
                            f"Sigue FALLANDO (overall {verdict.get('overall')}/5). "
                            f"Veredicto: {verdict.get('veredicto', '')}\n\n{evidence}")
            _incident(scenario, verdict, existing, rounds)
            return {"initiative": existing, "task": None, "round": rounds, "created": False}

        # Title = a clean, stable summary, NOT a truncated verdict: the verdict is one round's opinion, and the
        # evolving assessment belongs in the rounds below, which is where it goes.
        scores = verdict.get("scores") or {}
        weak = sorted((v, k) for k, v in scores.items() if isinstance(v, (int, float)))[:2]
        weakest = ", ".join(k for _, k in weak)
        title = (f"Caso de uso «{scenario.id}» (tier {scenario.tier}) no pasa"
                 + (f" — flojea en {weakest}" if weakest else ""))
        slug = _slug(scenario.id)
        num, note = claim_initiative(slug, title=title)
        ini = f"V2-{num:03d}"
        module = _module_for(scenario.id, mech)
        tnum, task = claim_task(
            module, f"uc-{slug}-fix", title=f"Revisar y arreglar el caso de uso «{scenario.id}»",
            priority="high", initiative=ini,
            body=f"## Qué hay que hacer\n\n"
            f"Leer la iniciativa **{ini}** (`meshkore.py show {ini}`): lleva la petición del usuario, qué cuenta "
            f"como éxito, la evidencia medida de cada corrida (veredicto del juez, informe de mecanismo, "
            f"intervenciones del watchdog y el transcript completo) y el comando exacto para reproducirlo "
            f"en un sandbox aislado.\n\n"
            f"Arreglar la causa en el dominio que la posee. El arnés de casos de uso NO parchea el motor: "
            f"mide. Si la causa resulta estar en el propio arnés, dilo en la iniciativa y arréglalo ahí.\n\n"
            f"## Contrato de cierre (esto es lo que cierra el bucle)\n\n"
            f"Al terminar, **crea una tarea de verificación** en este mismo módulo:\n\n"
            f"    meshkore.py new task id=T<siguiente> slug=uc-{slug}-verify module={module} "
            f"initiative={ini} priority=high title=\"Re-probar {scenario.id}\" --body-file <qué cambiaste>\n\n"
            f"- cuerpo: qué cambiaste, en qué ficheros, y qué esperas ver en la próxima corrida\n\n"
            f"Esa tarea es la SEÑAL de que toca re-probar. El arnés busca tareas abiertas con "
            f"`slug=uc-<caso>-verify` y vuelve a correr ese caso; la nueva corrida se añade como una ronda más "
            f"en {ini}. Sin esa tarea, nadie sabe que el caso está listo para re-probarse.\n\n"
            f"## No hagas\n\n"
            f"- No abras otra iniciativa para este caso: {ini} ES el workspace de este caso de uso.\n")
        note.append(
            f"# Caso de uso `{scenario.id}` — tier {scenario.tier}, {scenario.locale}\n\n"
            f"{_HANDOFF}\n"
            f"## Qué pide el caso\n\n"
            f"El usuario (simulado por un modelo que imita a una persona real, con petición deliberadamente "
            f"incompleta) abre con:\n\n> {scenario.opening_line}\n\n"
            f"### Qué cuenta como éxito\n\n{scenario.success_checks}\n\n"
            f"{_REPRO.format(sid=scenario.id)}\n"
            f"## Ronda 1 — {stamp}\n\n"
            f"Veredicto del juez: **{verdict.get('veredicto', '')}**\n\n{evidence}\n"
            f"## Tarea de arreglo\n\n`T{tnum}` (`meshkore.py show T{tnum}`)\n")
        _incident(scenario, verdict, note, 1)
        return {"initiative": note, "task": task, "round": 1, "created": True}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


def pending_verifications() -> list[dict]:
    """Verify tasks the fixing agent has left for us — the other half of the handoff contract.

    An OPEN task whose slug is `uc-<case>-verify` means "I changed something, run this case again". Returns
    the case slug so a re-test batch can be assembled from it.
    """
    if not _notes().available():
        return []
    return [{"slug": s, "task": Note(r["id"])} for s, r in _open_verify_tasks()]


def scenarios_awaiting_verification(registry: dict) -> list[dict]:
    """Resolve each pending verify task to the scenario id the harness can actually run.

    The task file carries a SLUG (`_slug(scenario.id)`, kebab-cased) because that is what makes a readable
    filename — so getting back to `three-tasks-at-once` or `quick-fact-opening-hours__es` means matching
    against the live registry rather than reversing the slug, which is lossy by construction (`__` collapses).
    An unresolvable slug is REPORTED, never skipped in silence: it means someone renamed a scenario out from
    under an open task, and swallowing that would leave the fixing agent waiting for a re-test that never runs.
    """
    by_slug = {_slug(sid): sid for sid in registry}
    # The fixing agent writes these filenames by hand, and on 2026-08-20 FOUR of its eight re-test requests
    # were invisible here: two carried the RAW scenario id (`…-book-hotel-night-known__es-verify.md`, where the
    # convention collapses `__` to `-`) and two a TRUNCATED slug (`find-theatre-tickets`, missing the locale).
    # Refusing them is technically right and practically useless — the agent waits for a re-test that never
    # runs, and this side reports an orphan that is really just a spelling difference. So two fallbacks, both
    # of which must be UNAMBIGUOUS to count:
    #   1. slugify the slug again — that absorbs a raw id, `__` and all;
    #   2. a unique PREFIX match — `find-theatre-tickets` resolves only while exactly one case starts with it.
    # An ambiguous prefix stays unresolved and gets reported, because guessing which case the agent meant is
    # how a fix gets verified against the wrong scenario.
    def _resolve(slug: str) -> tuple[str | None, str]:
        if slug in by_slug:
            return by_slug[slug], ""
        if (again := _slug(slug)) in by_slug:
            return by_slug[again], ""
        hits = sorted(sid for sl, sid in by_slug.items() if sl.startswith(slug))
        if len(hits) == 1:
            return hits[0], ""
        if hits:
            # `find-theatre-tickets` matches __es and __us (2026-08-20, T441 and T443). Do NOT choose: verifying a
            # fix against the wrong locale produces a verdict that looks good and proves nothing. Report which
            # cases are ambiguous, which is the only way to rename the task and proceed.
            return None, "ambiguo entre " + " y ".join(hits)
        return None, "ningún caso del catálogo empieza por ese slug"

    out = []
    for pend in pending_verifications():
        sid, why = _resolve(pend["slug"])
        out.append({"slug": pend["slug"], "task": pend["task"], "scenario": sid, "why": why})
    return out


def close_verification(task: Note, *, round_no: int | None = None) -> bool:
    """Mark a verify task done once its case has actually been re-run.

    Without this the task stays open forever and every later `--verify` batch re-runs the same case — the loop
    would never converge. The note says which round holds the evidence so the fixing agent reads the outcome in
    the initiative, not here.
    """
    try:
        stamp = _dt.date.today().isoformat()
        ronda = f" (ronda {round_no})" if round_no else ""
        task.append(f"\n## Re-probado por el arnés — {stamp}\n\n"
                    f"El caso se volvió a correr en un sandbox aislado a raíz de esta tarea. El resultado"
                    f"{ronda} está en la iniciativa, con su transcript y su informe de mecanismo. Si sigue "
                    f"fallando, la iniciativa es el sitio donde continúa el trabajo — no hace falta una tarea "
                    f"nueva.\n")
        _notes().call("set", task.id, "status=done")
        return True
    except Exception:  # noqa: BLE001
        return False


# ── the CONTINUOUS loop (operator, 2026-08-18) ────────────────────────────────────────────────────────────
# "Each use-case initiative has only TWO states: an error task describing what must be fixed, and a second task
# telling you that you can test again. If it did not work, close it and create a new one with a task stating what
# the NEW error is."
#
# Why rotate instead of appending a round 3: a re-test that fails is not more evidence about the SAME error —
# the previous error was addressed, and what remains is a DIFFERENT one (measured, not assumed: V2-121's round
# 2 had all three of its original blockers genuinely fixed and failed for a fourth reason, in a rule one layer
# up). Piling that onto the same record makes the dev agent read three superseded diagnoses to find the live one.
# One initiative = one concrete error + its task, and its status readable at a glance.

def rotate_failure(result: dict, *, scenario, sandboxed: bool, previous: Note | None = None) -> dict:
    """Close the current initiative for this case and open a SUCCESSOR for the error that remains.

    Returns the same shape as `file_failure` plus `closed`, so a caller can report both halves. Fail-open: the
    verdict is already earned, and bookkeeping must never take down a batch.
    """
    try:
        prev = previous or find_initiative(scenario.id)
        created = file_failure(result, scenario=scenario, sandboxed=sandboxed, force_new=True)
        if created.get("error") or not created.get("initiative"):
            return created
        if prev is not None:
            # Point the SUCCESSOR back at its predecessor. The round that triggered the rotation was appended
            # to the OLD initiative by the runner (it still held the open one at the time), so the transcript
            # and the watchdog log for the failure being described live there.
            anchor = "## Qué pide el caso"
            _notes().call(
                "replace", created["initiative"].id, "--old", anchor, "--new",
                f"> **Viene de {prev.id}** (cerrada). El error ANTERIOR se arregló; este es el que quedó al "
                f"re-probar.\n>\n> La corrida que lo detectó —transcript completo, informe de mecanismo e "
                f"intervenciones del watchdog— está en la ÚLTIMA ronda de esa iniciativa cerrada. Aquí abajo va "
                f"el veredicto y los números; el detalle narrativo, allí.\n\n{anchor}")
            verdict = (result.get("verdict") or {}).get("veredicto", "")
            close_initiative(
                prev,
                reason=("Se re-probó el caso tras el arreglo y **sigue fallando, por un motivo distinto**. Lo "
                        f"que midió esta última corrida: _{verdict[:300]}_"),
                successor=created["initiative"].id)
            created["closed"] = prev
        return created
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


def note_inconclusive(scenario_id: str, *, detail: str) -> Note | None:
    """A re-test that died on INFRASTRUCTURE: leave a dated note in the workspace, close NOTHING.

    An INFRA run is not a verdict, so it must not close the initiative (the fix might be perfect) nor rotate it
    (there is no remaining error to describe). But the verify task was already CONSUMED by `run.py --verify`, so
    without this note the fixing agent sees their task gone, no new round, and no way to tell "I was re-tested and
    still failed" from "nobody ran it". Writing the note keeps the queue honest: the case falls back to
    `awaiting_fix` with its history saying why.
    """
    note = find_initiative(scenario_id)
    if note is None:
        return None
    try:
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        note.append(f"\n\n## Re-test NO CONCLUYENTE — {stamp}\n\n"
                    f"Se re-probó tras el arreglo y la corrida **no llegó a producir veredicto**: `{detail}`.\n\n"
                    f"Eso es un fallo del ARNÉS o del transporte, **no del arreglo** — esta iniciativa NO se cierra "
                    f"ni se rota, porque no hay error nuevo que describir. La tarea de verificación ya se consumió, "
                    f"así que para que el bucle vuelva a probarlo hace falta **una tarea de verificación nueva** "
                    f"(`slug=uc-<caso>-verify`, abierta).\n")
        return note
    except Exception:  # noqa: BLE001
        return None


def close_on_pass(scenario_id: str, *, verdict: str, overall) -> dict:
    """A case that PASSES its re-test: close its initiative, the work is done.

    Left deliberately narrow — it closes the workspace and says why, and does NOT touch the scoreboard (that is
    `status.py`'s job and already happened).
    """
    # GROUPED case: the umbrella belongs to the OTHER cases too, so a single case passing must not close it.
    # Its round is recorded there instead — that record is where whoever fixed it looks for the answer.
    if (umbrella := grouped_for(scenario_id)) is not None:
        try:
            rounds = _rounds(umbrella) + 1
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
            umbrella.append(f"\n\n## Ronda {rounds} · `{scenario_id}` — {stamp}\n\n"
                            f"**PASA** (nota del juez **{overall}**/5, umbral 4). Veredicto: _{verdict[:300]}_\n\n"
                            f"Este caso deja de estar en la lista agrupada cuando se borre su línea de "
                            f"`initiative.GROUPED`; la iniciativa sigue ABIERTA mientras queden casos del grupo "
                            f"por pasar.\n")
        except Exception:  # noqa: BLE001
            pass
        return {"closed": None, "grouped": umbrella}

    note = find_initiative(scenario_id)
    if note is None:
        return {"closed": None}
    ok = close_initiative(note, reason=(
        f"Re-probado tras el arreglo y **PASA** (nota del juez **{overall}**/5, umbral 4). Veredicto: "
        f"_{verdict[:300]}_\n\nSi este caso vuelve a fallar en el futuro se abrirá una iniciativa NUEVA: esta "
        f"queda como el registro de un error concreto que se cerró, no como un hilo abierto indefinidamente."))
    return {"closed": note if ok else None}
