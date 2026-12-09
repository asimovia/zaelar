"""
Initiative CLOSURE: ensuring the context does not fall behind the code (2026-08-14).

Operator request: *“add updating the context, docs, and diagrams to the plan… there should be
workflows to help with this”*. The debt was measurable: the content-alignment log was at 2.88 and the engine
was at 2.94 — **six versions of drift**, with V2-092 and the entire latency block unreflected.

A workflow that someone has to remember to run gets forgotten. This is the AUTOMATIC half: a deterministic guard for
what can be checked without leaving the engine repo.

What it checks:
  1. Every `V2-xxx` initiative cited as a decision in `CLAUDE.md` has its record in the project notes.
     (The typical failure: the decision is written down and the initiative is forgotten — or vice versa.)
  2. IDs are not repeated across files. It has happened before: V2-090 and V2-091 were taken, and the new work started
     numbered as V2-090, which also overwrote two unrelated files via sed.
  3. Every V2 initiative's id is its number (`show V2-046` finds it).
  4. Every `delivered` initiative is cited in `CLAUDE.md`. Delivering without leaving the decision written down is
     exactly how six versions of drift accumulate.

What it CANNOT check from here (and why): alignment with `web/` and the content log lives in the
PRIVATE root repo, and this repo is PUBLIC — a test here cannot depend on a file that does not travel with
it. That half is covered by the closure workflow of the workspace root.

⚠️ **The project notes (`.meshkore/`) never travel with this repo** (tests/_project.py), so
the initiatives are LOCAL to the operator’s machine and do not travel with the public repo. This is therefore a
LOCAL HYGIENE guard, not a CI gate: where there is no roadmap, it skips entirely instead of failing. The first version
of this file did not do that, and a test was committed that blew up in any clean clone — the same mistake that had
already been caught twice today (the lead-in harness without an event loop, and the nonexistent `_DATA_DIR` in the
YouTube test): **a test that has only been tested on one machine is not tested.**
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests import _project

ENGINE = Path(__file__).resolve().parents[3]
# The initiatives, tasks and the decision log are records of the local project database (tests/_project.py).
# 2026-09-15 — the decision log moved OUT of CLAUDE.md (which is a rules file, loaded whole by every agent) into its
# own note, `docs/decisions`. The property this guard protects is unchanged — «delivering without writing the decision
# down is how the next agent repeats the work» — only where it is written. Both the live log and its archive count:
# an archive pass leaves the citation in the live log's index, and a citation that has aged into the archive is
# still a citation.


def _decisions() -> str:
    out = (ENGINE / "CLAUDE.md").read_text(encoding="utf-8")
    for ref in ("docs/decisions", "docs/decisions-archive"):
        if _project.exists(ref):
            out += _project.doc(ref)
    return out


CLAUDE = ENGINE / "CLAUDE.md"

_ID_RE = re.compile(r"\bV2-(\d{3})\b")
#: An initiative's id is its number, or its number and a short part letter (`V2-776-J`, a part of V2-776).
_OWN_ID = re.compile(r"V2-\d{3}(?:-[A-Z][A-Za-z0-9]{0,2})?")


def _key(rid: str) -> str:
    return rid if _OWN_ID.fullmatch(rid) else f"V2-{_ID_RE.search(rid).group(1)}"


# Initiative annexes, not initiatives: `V2-046-PROMPT-encargo-…` was the assignment accompanying `V2-046`, and
# `V2-851-annex-f0-baselines` a working sheet of V2-851. They are docs now (`docs/roadmap/…`, `initiative: V2-xxx`).
_ANNEX = ("-PROMPT-", "-annex-")


def _initiative_rows() -> list[dict]:
    if not _project.available():
        return []
    return [r for r in _project.query("initiative") if _ID_RE.search(r["id"]) and not any(a in r["id"] for a in _ANNEX)]


def _initiatives() -> dict[str, dict]:
    """V2-nnn → its record. Archived initiatives count: archiving is not deletion."""
    out: dict[str, dict] = {}
    for r in _initiative_rows():
        out.setdefault(_key(r["id"]), r)
    return out


# ── THE RATchet ───────────────────────────────────────────────────────────────────────────────────────────────
# When this guard was added, 21 decisions cited in `CLAUDE.md` had no initiative file. This is old, real debt
# from when the initiative was not part of closure. We do NOT invent 21 retroactive initiatives: that would be
# fabricating history nobody lived, and a post hoc initiative written without the session in front of you is worthless.
#
# So the guard works as a RATCHET: known debt is declared here, in plain sight, and the test fails if
# someone ADDS a new one. Whenever one of these is properly documented, it is removed from the list and the bar rises.
# A guard that requires cleaning up the past before protecting the future is never adopted.
_DEUDA_SIN_INICIATIVA = {
    "V2-017", "V2-022", "V2-024", "V2-025", "V2-026", "V2-027", "V2-028", "V2-029", "V2-030", "V2-039",
    "V2-045", "V2-063", "V2-065", "V2-067", "V2-078", "V2-080", "V2-082", "V2-083", "V2-084", "V2-087",
    "V2-089",
}


def _delivered(r: dict) -> bool:
    return str((r.get("extra") or {}).get("status_was", "")).lower() == "delivered"


# The roadmap does not travel with the repo: without it there is nothing to check, and skipping is the correct
# response — do not fail, and certainly do not silently “pass” while pretending something was verified.
pytestmark = _project.skip_if_absent


def test_hay_iniciativas():
    assert _initiatives(), "hay iniciativas pero ninguna con id V2-nnn: ¿cambió el formato del id?"


def test_cada_id_esta_una_sola_vez():
    """It happened before and cost us: V2-090/091 were taken, the new work was numbered V2-090, and a `sed` renumbering
    overwrote two unrelated files (the observability initiative and the public-boundary initiative)."""
    vistos: dict[str, list[str]] = {}
    for r in _initiative_rows():
        vistos.setdefault(_key(r["id"]), []).append(r["id"])
    repes = {k: v for k, v in vistos.items() if len(v) > 1}
    assert not repes, f"ids duplicados en el roadmap: {repes}"


def test_cada_iniciativa_responde_a_su_numero():
    """`show V2-046` has to find V2-046: an initiative whose id is a longer stem breaks every lookup by number."""
    malos = [r["id"] for r in _initiative_rows() if not _OWN_ID.fullmatch(r["id"])]
    assert not malos, f"iniciativas cuyo id no es su número (rompe cualquier búsqueda por id): {malos}"


def test_toda_decision_citada_en_CLAUDE_tiene_su_iniciativa():
    """The decision is written in `CLAUDE.md` and the file is forgotten — or vice versa. Either half
    on its own leaves the context telling half a story."""
    body = _decisions()
    files = _initiatives()
    citados = {f"V2-{m}" for m in _ID_RE.findall(body)}
    faltan = sorted(i for i in citados if i not in files and i not in _DEUDA_SIN_INICIATIVA)
    assert not faltan, (
        f"el diario cita {faltan} y no existe su iniciativa en el proyecto (meshkore.py query initiative). "
        f"Cerrar una iniciativa son las DOS mitades — o añádela, o (si es deuda vieja de verdad) declárala en "
        f"_DEUDA_SIN_INICIATIVA con un motivo.")


def test_la_deuda_no_crece_ni_se_queda_rancia():
    """The ratchet works both ways: the debt list cannot grow, and if someone documents one of these,
    they must DELETE it from here (otherwise the guard would stop watching an ID that is already covered)."""
    files = _initiatives()
    ya_cubiertas = sorted(i for i in _DEUDA_SIN_INICIATIVA if i in files)
    assert not ya_cubiertas, (
        f"{ya_cubiertas} ya tienen iniciativa: quítalas de _DEUDA_SIN_INICIATIVA para que el guarda las vigile")
    assert len(_DEUDA_SIN_INICIATIVA) <= 21, "la deuda histórica solo puede BAJAR"


@pytest.mark.parametrize("iid", sorted(i for i, r in _initiatives().items() if _delivered(r)))
def test_toda_iniciativa_entregada_esta_citada_en_CLAUDE(iid):
    """`delivered` without a citation in `CLAUDE.md` = completed work that the next agent will not find. That is how
    six versions of drift accumulated."""
    body = _decisions()
    assert iid in body, (
        f"{iid} está entregada y no se menciona en docs/decisions — añade su decisión clave o baja el status")


# ── the verification task hangs off the CASE, not the fix (2026-08-20) ─────────────────────────────────────
#
# The use-case harness picks up the contract’s return half by reading the task `T<n>-uc-<slug>-verify` while it is
# open and matching `<slug>` against SCENARIO IDs. A task named after the DEFECT —
# “abrir-pagina”, “sesion-acabada”, “narrar-trabajo”, “login-pendiente” — does not resolve, and then announces
# work nobody will pick up: the board says verification is pending when it is not.
#
# Done FOUR times the same night (T428, T429, T435, T437). The harness already warns, but only when someone
# runs `--verify`; this catches it during closure, which is when the mistake is made.
#
# If a fix has NO case exercising it, that is itself useful information and must be written down — do not
# invent a scenario name for it.
def _pending_verify_slugs() -> list[tuple[str, str]]:
    out = []
    for r in _project.query("task", "module=nucleo"):
        m = re.match(r"T\d+-uc-(.+)-verify$", r["id"])
        if m and r.get("status") in ("backlog", "active"):
            out.append((r["id"], m.group(1)))
    return out


def test_toda_tarea_de_verificacion_pendiente_apunta_a_un_caso_real():
    try:
        import sys
        sys.path.insert(0, str(ENGINE))
        from tests.use_cases.e2e.agent import scenarios as _SC
        registry = _SC.registry()
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no se puede leer el catálogo de escenarios: {e}")

    huerfanas = []
    for name, slug in _pending_verify_slugs():
        # EXPLICIT EXIT. Some cross-cutting defects are legitimately re-tested across the entire batch rather than in one case
        # (V2-133: “fabricated progress” appeared in 8 of 12). Forcing a fake scenario ID onto them would be worse
        # than the problem. But it must be STATED in the task, because the harm is not the name: it is that the
        # board announces verification nobody will pick up.
        try:
            # no backticks: the exit is written in prose and sometimes includes `--verify` as code
            _txt = _project.doc(name).replace("`", "")
            if "NO la recoge --verify" in _txt:
                continue
        except Exception:
            pass
        if slug in registry or f"{slug}__es" in registry or slug.replace("-es", "__es") in registry \
                or slug.replace("-us", "__us") in registry:
            continue
        huerfanas.append(f"{name} (slug «{slug}»)")
    assert not huerfanas, (
        "tareas de verificación cuyo slug NO es un id de escenario, así que el arnés no las recogerá y "
        f"anuncian trabajo que nadie va a coger: {huerfanas}. La tarea se cuelga del CASO que ejercita el "
        "arreglo, no del nombre del arreglo. Si ningún caso lo ejercita —porque el defecto es transversal y su "
        "re-test es la tanda entera— escribe «NO la recoge --verify» en la tarea y explica cómo se re-prueba: "
        "es una salida legítima, pero tiene que estar dicha.")
