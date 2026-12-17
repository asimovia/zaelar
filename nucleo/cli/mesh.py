"""Worker bridge for network discovery and service calls. Send the original request in its language,
with absolute dates. Check the returned skill before using it. Continue an open exchange by thread id.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from nucleo.cli import mesh_converse as _converse

_USAGE = ['hbmesh find "<errand>"                       # who can serve it, with each agent\'s skills (asks nobody)',
          'hbmesh serve "<errand>" [--prompt "…"] [--field k=v] [--agent <agent_id>]   # find AND ask; '
          '--agent asks THAT one of the agents `find` returned first',
          _converse.CALL, _converse.ANSWER, _converse.REPORT]
_HINT = ("the errand is ONE quoted argument, and nothing but the flags shown follows it (no bare words after the "
         "errand). Copy a form above.")


class _Parser(argparse.ArgumentParser):
    """V2-776 K3 (demo passes 56-58): a worker invented `--agent ybana` and passed the errand unquoted, one lost
    round each time. The usage line IS the worker's guide, so a misuse answers the two exact forms as JSON."""

    def error(self, message):  # noqa: D401
        print(json.dumps({"ok": False, "reason": message, "usage": list(_USAGE), "hint": _HINT}, ensure_ascii=False))
        raise SystemExit(2)


def main(argv: list[str] | None = None) -> int:
    ap = _Parser(prog="hbmesh", description="preguntar a la red MeshKore quién puede hacer esto",
                 epilog="\n".join(_USAGE) + "\n" + _HINT, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_find = sub.add_parser("find", help="quién puede servir este encargo (no lo pide)")
    p_find.add_argument("errand", nargs="?", default="")
    p_find.add_argument("--limit", type=int, default=5)
    # One surface for the three verbs: `call` names his words with `--errand`, and a worker that learned that shape
    # writes it on `find`/`serve` too — the flag is the same field as the positional, never a second meaning.
    p_find.add_argument("--errand", dest="errand_flag", default="")

    p_serve = sub.add_parser("serve", help="buscar Y pedirlo, reutilizando la ruta ya aprendida")
    p_serve.add_argument("errand", nargs="?", default="")
    p_serve.add_argument("--errand", dest="errand_flag", default="")
    p_serve.add_argument("--prompt", default="", help="el encargo con FECHAS ABSOLUTAS y todos los datos")
    # V2-487 · repetible: `--field city=New York --field country_code=US`. Un agente que rechaza el texto libre
    # contesta 400 diciendo QUÉ campos quiere (`agent_asks`); esto es por dónde se le vuelve a preguntar. Aquí
    # no hay esquema de nada: la clave y el valor los pone quien tiene el encargo.
    p_serve.add_argument("--field", action="append", default=[], metavar="CLAVE=VALOR",
                         help="campo estructurado del propio agente; repetible")
    # V2-831 A1 — `find` names agents and the worker then wants ONE of them (it invented `--agent ybana` on every
    # pass that refused it): the natural shape is declared, and it only reorders what the network returned.
    p_serve.add_argument("--agent", default="", help="the agent_id from `find` to ask first")

    _converse.add_parsers(sub)

    a = ap.parse_args(argv)
    if a.cmd in ("find", "serve"):
        a.errand = (a.errand or getattr(a, "errand_flag", "") or "").strip()
        if not a.errand:
            ap.error("the errand is required: hbmesh %s \"<errand>\"" % a.cmd)
    try:
        from nucleo import mesh_agents
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"ok": False, "reason": f"la red no está disponible: {e}"}, ensure_ascii=False))
        return 0

    if a.cmd in ("call", "answer", "report"):
        from nucleo import untrusted as _u
        res = getattr(_converse, a.cmd)(a)
        rules = res.pop("next", None)                 # OUR rules ride outside the fence that marks the stranger's data
        print(json.dumps({**_u.fence_tree(res), **({"next": rules} if rules else {})}, ensure_ascii=False, default=str))
        return 0

    if a.cmd == "find":
        res = mesh_agents.find(a.errand, limit=a.limit)
        skills = _converse.skills_for(res.get("agents") or [])
        # Only what the worker needs to decide, not the Oracle's full record: an agent id, where it serves and
        # what it says it does. Dumping the raw result would put ~20 scoring fields into the worker's context
        # on every errand, and V2-117 is what that costs.
        print(json.dumps({"ok": bool(res.get("agents")), "intent": res.get("intent"),
                          "agents": [{"agent_id": x.get("agent_id"), "endpoint": x.get("endpoint"),
                                      "capabilities": x.get("capabilities") or [],
                                      "skills": skills.get(str(x.get("agent_id"))) or []}
                                     for x in res.get("agents") or []]}, ensure_ascii=False))
        return 0

    campos: dict = {}
    for par in a.field or []:
        clave, sep, valor = str(par).partition("=")
        if not sep or not clave.strip():
            print(json.dumps({"ok": False, "reason": f"`--field {par}` no tiene la forma clave=valor"},
                             ensure_ascii=False))
            return 0
        valor = valor.strip()
        # Un número enviado como texto lo rechazan algunos agentes (`adults: "2"`), y convertirlo aquí no
        # supone nada del dominio: es la forma del valor, no su significado.
        campos[clave.strip()] = int(valor) if valor.lstrip("-").isdigit() else valor
    cleared = _leave_gate(a.errand, a.prompt or a.errand, a.agent)
    if not cleared.get("ok") or cleared.get("status") == "pending":
        print(json.dumps(_not_cleared(cleared), ensure_ascii=False))
        return 0
    prompt = str((cleared.get("result") or {}).get("prompt") or a.prompt or a.errand)
    res = mesh_agents.serve(a.errand, prompt, campos or None, **({"agent_id": a.agent} if a.agent else {}))
    # V2-778 F4-32 — an agent's answer is a stranger's text: every string neutralised (it cannot forge a fence or a
    # [SECURITY] header), and the shape kept, with one label saying what it is, for the worker that reads it
    from nucleo import untrusted as _u
    if isinstance(res, dict):
        res = _u.fence_tree(res)
    _to_the_sheet(res)
    print(json.dumps(res, ensure_ascii=False, default=str))
    return 0


def _leave_gate(errand: str, prompt: str, agent: str) -> dict:
    """V2-851 F2 — the errand text leaves this machine to a third party: the worker's session clears it at its exit
    gate first (`/api/worker/act` `mesh_serve`: outbound scan, consent, the session's taint). A process that is not a
    managed worker (no `ZAELAR_TASK_ID`: his own terminal) has no session to gate and no bridge to ask through."""
    if not os.getenv("ZAELAR_TASK_ID"):
        return {"ok": True, "result": {"prompt": prompt}}
    from nucleo.cli import bridge
    tid, tok = bridge._tid_token()
    return bridge.post("/api/worker/act", {"task_id": tid, "token": tok, "action": "mesh_serve",
                                           "payload": {"errand": errand, "prompt": prompt, "agent": agent}}) or {}


def _bridge_end_turn(res: dict) -> str:
    from nucleo.cli import bridge                  # the question is durable: the session ends and resumes with his answer
    return bridge._END_TURN.format(ask_id=str(res.get("corr_id") or ""))


def _not_cleared(res: dict) -> dict:
    if res.get("status") == "pending":
        return {"ok": False, "status": "pending", "corr_id": res.get("corr_id"),
                "reason": "the operator is asked first (this session read text written by others, or his rule asks): "
                          "nothing was sent. " + _bridge_end_turn(res)}
    return {"ok": False, "reason": str(res.get("error") or "the exit gate refused it: nothing was sent")}


def _rows_in(data, depth: int = 0) -> list[dict]:
    """The first list of named records in an agent's answer, as sheet rows. Shape-agnostic: an agent's answer has no
    schema of ours, so it is read the way a person would — a list of things with a name.

    V2-782 (measured 2026-10-10 over ten rounds): these rows were the sheet's FIRST rows in six cases and the junk
    the turn then recycled — eBay car PARTS for «a used car», a sauna for «a barber», hotels whose `rating` 8.8 was
    DROPPED here. So a row now keeps the rating, the phone and the location the agent sent, travels through the
    service's one shape (origin `mesh`, so the sheet's candidacy rule and the turn can tell a network lead from a
    vetted candidate), and the batch is capped: eight leads from a stranger are a start, twenty are a sheet."""
    if depth > 4:
        return []
    if isinstance(data, list):
        rows = []
        for x in data:
            if isinstance(x, dict) and (x.get("title") or x.get("name")):
                from search.result import Candidate as _C
                # V2-831 R9: a value travels AS THE AGENT SENT IT — `str()` of `rating: {value, count}` truncated to
                # 24 chars painted «{'value': 100, 'count': » on the card. A text is capped here; a structure is
                # flattened by the ONE door that knows the sheet's slots (`widgets/results/record.flat`).
                def _v(*keys, cap):
                    v = next((x[k] for k in keys if x.get(k)), "")
                    return v if isinstance(v, (dict, list)) else str(v)[:cap]
                cand = _C(title=str(x.get("title") or x.get("name"))[:160],
                          url=str(x.get("url") or x.get("link") or x.get("href") or "")[:500],
                          price=_v("price", "amount", cap=40), rating=_v("rating", "score", "stars", cap=24),
                          phone=_v("phone", "tel", "telephone", cap=40),
                          subtitle=_v("location", "address", "city", cap=120),
                          image=str(x.get("image") or x.get("thumbnail") or "")[:500], origin="mesh")
                rows.append(cand.to_row())
        if rows:
            return rows
        data = {str(i): v for i, v in enumerate(data)}
    if isinstance(data, dict):
        for v in data.values():
            if (rows := _rows_in(v, depth + 1)):
                return rows
    return []


#: How many of a network agent's rows reach the sheet at once (V2-782; was 20, see `_rows_in`).
_MESH_ROWS_CAP = 8


def _to_the_sheet(res) -> None:
    """V2-781 T528 — a network agent's rows go to the errand's sheet NOW, like a web search's (`hand_search_rows`):
    at 1.5 min the worker held 10 listings from an agent and the sheet stayed empty until minute 6. Fail-soft."""
    try:
        rows = _rows_in((res or {}).get("data")) if isinstance(res, dict) and res.get("ok") else []
        if rows and os.getenv("ZAELAR_TASK_ID"):
            from nucleo.cli import widget as widget_cli
            from nucleo.network_rows_gate import MARK     # the bridge refuses it for a document errand
            widget_cli._act("widget_data", {"widget_id": "results", "action": "append",
                                            "payload": {"items": rows[:_MESH_ROWS_CAP], MARK: True}})
    except Exception as e:  # noqa: BLE001 — the worker still gets its answer on stdout
        print(json.dumps({"sheet_append_failed": str(e)[:200]}), file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
