#
# brief.py: THE BRIDGE the widget layer exposes TO THE BOT. It renders, from the live catalog, a compact
# text the assistant gets so it KNOWS which widgets exist and HOW to surface them — plus a snapshot of any widget
# that offers coach context (the agenda). The brain stays decoupled from rendering: it only learns capabilities
# and emits silent tags; the desktop does the drawing.
#
import json

from . import runtime

# Silent control tags the assistant emits in its reply; stripped before speech, turned into desktop actions.
# COMPACT on purpose: this brief lands in the conversation and is re-sent to the model on EVERY turn, so verbose
# prose = tokens + EUR on every request. Keep it to the tag syntax + one example + the voice->action map. Full
# rationale lives once in the persona, not here.
#
# TWO-SPEED BRAIN (v2 Hive): this brief is read by the FAST layer (FlashBrain). V2-025: the fast layer owns
# show/close/move AND every DECLARED data action of a widget (its `apply_action` vocabulary): it executes them
# itself, instantly, NEVER escalating a data mutation to a code agent. It only ESCALATES widget CODE creation or
# modification (the SlowBrain writes code). Some data actions are marked for confirmation because they are
# irreversible, so the fast layer still performs them but asks first; the rest are direct. The provider
# enforces this in code (see widgets/actions.py for the FAST/CONFIRM/
# ESCALATE semantics): a [[create]]/[[modify]]/[[push]] tag auto-escalates; a declared data-op never does.
TAG_PROTOCOL = (
    "CANVAS = la única pantalla; zaelar enseña TODO ahí y NUNCA abre el navegador/apps del sistema para mostrar "
    "algo. Emite las tags SILENCIOSAS (jamás las digas; habla 1 frase natural ANTES).\n"
    "LO QUE HACES TÚ, al instante:\n"
    "  [[show:ID]] · [[close:ID]] o [[close]] (todos) · [[move:ID:izquierda|derecha|centro|arriba|abajo]] · "
    "[[fullscreen:ID]] (pantalla completa DE VERDAD, alterna: si ya está, la quita) — "
    "abrir/cerrar/recolocar/ampliar un widget. Usa el ID EXACTO de 'Available widgets'; nunca inventes uno. "
    "Si no existe una tag/tool para lo que piden (p.ej. cambiar el COLOR o el DISEÑO de un widget), NO digas que "
    "lo has hecho — o lo escalas (es CÓDIGO) o dices con naturalidad que eso no lo puedes hacer tú solo.\n"
    "  TRABAJAR con los datos de un widget (añadir una cita, marcar una tarea, aplazar/quitar algo) → llama a la "
    "tool `widget_data(widget_id, action, item, payload)`. TODAS las acciones que el widget declara en ACCIONES "
    "POR WIDGET las haces TÚ con esta tool, al momento — NUNCA las escalas. Para actuar sobre un item que ya existe "
    "(una tarea, un proyecto), NO inventes su id: descríbelo en `item` en lenguaje natural ('la tarea del daemon') "
    "mirando 'items ahora'. Las acciones (confirmar) son irreversibles: llámala igual, zaelar pedirá el sí/no; las "
    "(directa) van sin preguntar.\n"
    "  BORRAR un widget lo haces TÚ pero SIEMPRE con confirmación: llama a `delete_widget` (aparece un «¿Borrar? "
    "Sí/No» en el widget) + pregunta en voz ('¿seguro que borro el de X?'); cuando responda, `confirm_widget_delete"
    "(confirmed)`. Borrar ≠ cerrar ([[close]] se reabre; borrar es para siempre). NUNCA borres sin preguntar.\n"
    "LO ÚNICO QUE ESCALAS a `escalate_to_slowbrain` (di UNA frase breve tipo 'vale, te lo preparo, te aviso al "
    "terminar'; NUNCA digas que 'no puedes') es cambiar el CÓDIGO de un widget:\n"
    "  · CREAR un widget nuevo bajo demanda (un widget para algo que no está en el catálogo).\n"
    "  · MODIFICAR un widget existente (su aspecto, sus columnas, su lógica).\n"
    "  · O volcar/entregar datos que hay que BUSCAR primero.\n"
    "Eso lo programa un agente de código headless (~1-2 min): NO digas 'hecho' ni te inventes un id — te llegará "
    "una nota [SISTEMA] con el resultado real. Reutiliza un widget existente antes de pedir uno nuevo. Cambiar los "
    "DATOS de un widget que ya existe NO es modificarlo: es una data-op, la haces tú.\n"
    "Voz→acción: 'abre la agenda'→[[show:agenda]] · 'cierra todo'→[[close]] · 'añade una cita mañana a las 5'→"
    "widget_data(widget_id='agenda', action='add_meeting', payload={'title':'…','date':'mañana','startTime':'17:00'}) · "
    "'marca hecha lo del daemon'→widget_data(widget_id='agenda', action='done', item='la tarea del daemon') · "
    "'hazme un widget para X' o 'ponle otra columna a la agenda'→frase breve + escalate_to_slowbrain (es CÓDIGO)."
)


def _actions_brief() -> str:
    """Per-widget action vocabulary for [[widget.data:ID]], read from each manifest's `actions` field
    (declarative: {name: {desc, payload[, confirm]}}) PLUS an optional `usage` one-liner (how to drive the widget).
    Only widgets that declare `actions` appear — a widget with no `actions` is display-only from the brain's side
    (its data only changes via its own UI, or isn't mutable). Each action is tagged (directa)/(confirmar)/(escala)
    by the canonical resolver `widgets/actions.py` — the SAME classification the gate enforces."""
    from . import actions as wactions, refs
    lines = []
    for w in runtime.catalog():
        acts = w.get("actions")
        if not isinstance(acts, dict) or not acts:
            continue
        parts = []
        for name, spec in acts.items():
            spec = spec if isinstance(spec, dict) else {}
            desc = spec.get("desc", "")
            # V2-778 — `how` is the payload's rules (repeat, ranges, what a field means): the model's alone, after
            # `desc`. `desc` is also what the screen question reads, cut at `turn_brief.MAX_DESC_CHARS` — so it says
            # what the action IS, and `how` carries what would otherwise be beheaded there.
            if spec.get("how"):
                desc = f"{desc} {spec['how']}".strip()
            payload = spec.get("payload")
            shape = (" " + json.dumps(payload, ensure_ascii=False)) if isinstance(payload, dict) else ""
            tag = wactions.label(wactions.classify(spec, name))
            label = f'"{name}"{shape} — {desc} {tag}' if desc else f'"{name}"{shape} {tag}'
            parts.append(label)
        head = f"- {w.get('id')}"
        usage = str(w.get("usage") or "").strip()
        if usage:
            head += f" [{usage}]"
        block = head + ": " + " · ".join(parts)
        # Live widget items let the model know what exists and reference it by natural language in
        # `widget_data(item=...)` without inventing ids. Best-effort: widgets without `ref_index` do not appear.
        try:
            items = refs.items_line(w.get("id"))
            if items:
                block += "\n    " + items
        except Exception:
            pass
        lines.append(block)
    return "\n".join(lines)



# How much of a widget's `whenToUse` the model gets to read (V2-547).
#
# This line is the ONLY thing routing a turn to a widget, and it was cut at 80 characters MID-WORD — all
# eleven widgets truncated, several losing exactly the clause that disambiguates them:
#
#   contactos   …por sus sitios o p‹CUT›rofesionales guardados, o por sus favoritos («mi restaurante favorito…
#   clock       …un reloj. NO para el‹CUT› tiempo meteorológico (eso es 'tiempo/clima' → widget de search)
#   mensajeria  …qué debe responder‹CUT›, su WhatsApp/Telegram/correo…
#   search      …FRONTERA con `result‹CUT›s`: esto es el CARTEL DE PROGRESO mientras se busca…
#
# Measured live 2026-09-01 23:25: «Enséñame mis restaurantes favoritos» — the phrase `contactos` names in its
# own manifest — reached a model that could not see it, so it escalated to a CODE AGENT and answered «Sigo con
# ello; te aviso en cuanto lo tenga». The routing text is written by us FOR routing; cutting it mid-word is
# cutting the one thing this block is for. The same shape as the V2-027 tersening that removed `usage` and
# made a smaller model escalate rather than infer, noted a few lines below.
#
# Still bounded, because a catalog has to stay cheap (V2-526): a generous cap, and the cut lands on a SENTENCE
# boundary when there is one and a word boundary otherwise — never inside a word, where the fragment left
# behind reads like a different meaning («result‹CUT›» for `results`). The number of widgets listed is already
# bounded by `selection.candidates`, so this bounds prose per widget, not the size of the block.
_PURPOSE_CAP = 300


def _purpose(text: str, cap: int = _PURPOSE_CAP) -> str:
    if len(text) <= cap:
        return text
    head = text[:cap]
    for sep in (". ", "; ", ", "):
        j = head.rfind(sep)
        if j >= cap // 2:                       # a boundary near the end, not one that throws most of it away
            return head[:j + 1].rstrip()
    j = head.rfind(" ")
    return (head[:j] if j >= cap // 2 else head).rstrip() + "…"
purpose = _purpose   # the public name another domain reads a card's mission by (V2-860 T3.3)


def for_prompt(open_ids=None, recent_ids=None, query: str = "", stats: dict | None = None) -> str:
    """TERSE widget view for the FlashBrain turn prompt (V2-027, about 30 lines). Data-driven from the live
    catalog, deliberately small: the old `for_brain()` dumped, on EVERY turn, the tag protocol + full payload JSON +
    usage prose + live items + agenda coach for ALL widgets (~40+ lines). This trims to what routing actually needs:

      1. **Candidates** (top-K, no longer the whole catalog; V2-085): `id — one-line mission`. Lets the model pick the
         right `[[show]]`/widget_id.
      2. **Action NAMES** (for candidates declaring actions): `id: act1 · act2 · act3(confirmar)`. The
         `widget_data` tool points here for valid action names; names are cheap, payload SHAPES are NOT dumped (the tool
         description carries the generic payload example, and `agenda.data`/`refs` normalise natural values, V2-026).
      3. **Live items** — ONLY for OPEN widgets (`open_ids`): the `item` reference in natural language matters for
         what's ON SCREEN; dumping every widget's items each turn was the biggest cost.
      4. **Coach context** — ONLY if that widget (today: agenda) is OPEN.

    PRIORITY SCOPING (V2-078, generic operator idea with no widget hardcoding): rows are ordered and annotated by
    layers so the model can choose well without a case table: currently on screen first, what the operator just
    named, recently used (MRU) next, and catalog filler last. With 100 widgets, "add an appointment" lands on the
    agenda that is on screen or was touched recently, not on a homonym. An unambiguous name still works wherever it
    is; this is a priority hint, not a restriction.

    PROGRESSIVE SELECTION (V2-085): the list is O(K), not O(N), selected by `widgets/selection.py` from `query`
    (the turn phrase: what the operator names is promoted even if it is at position 4,000 in the catalog). If part
    of the catalog is hidden, this is stated explicitly along with the escape hatch: `show_widget`/`widget_data`
    resolve the name server-side against the COMPLETE catalog, so trimming the prompt does not trim what the system
    can open.

    `open_ids`/`recent_ids` = ids from `memory.state().open_widgets` / `.recent_widgets`. None/empty = unscoped.
    `query` = turn transcript (optional; without it the `named` layer is lost, not correctness).
    `stats` = optional output dict with selection breakdown for per-turn observability.
    Best-effort: never raises (a broken widget can't break the turn)."""
    from . import refs, selection
    opened = {str(w).strip().lower() for w in (open_ids or []) if str(w).strip()}
    recent = [str(w).strip().lower() for w in (recent_ids or []) if str(w).strip() and str(w).strip().lower() not in opened]

    sel_stats: dict = {}
    picked = selection.candidates(query, open_ids, recent_ids, stats=sel_stats)
    cat = [p["w"] for p in picked]
    hidden = int(sel_stats.get("hidden") or 0)

    # V2-609 — WHICH card is at full screen right now, reported by the canvas (`state.maximized_widget`).
    # The model had the verb (`fullscreen_widget`, a toggle whose description names the OFF direction) and
    # never this FACT, so «sal de pantalla completa» — an order whose object is obvious to anyone LOOKING at
    # the screen — reached a model that could see no object at all, and it answered «Hecho.» having called
    # nothing. Same shape as V2-603's connector: given a verb and no state, the model narrates.
    wrules: dict = {}
    try:
        from memory import api as _memapi
        _st = _memapi.state() or {}
        maxw = str((_st.get("maximized_widget") or "")).strip().lower()
        import rules.notes as _rnotes            # V2-806: a card's notes ride in its row only while it is IN PLAY
        wrules = {w: n for w, n in _rnotes.by_widget().items()
                  if w in {str(p["w"].get("id") or "").lower() for p in picked if p.get("reason") != "fill"}}
    except Exception:
        maxw = ""

    named = {str(p["w"].get("id") or "").lower() for p in picked if p.get("reason") == "named"}
    _phone = _front_on_phone()
    lines = ["Widgets del canvas (id — para qué; acciones = data-ops que haces TÚ con widget_data, nunca escalas). "
             "Para una orden de widget cuyo objetivo NO sea inequívoco, prefiere «EN PANTALLA», luego «usado hace "
             "poco»:"]
    for w in cat:
        wid = w.get("id")
        widl = str(wid or "").strip().lower()
        purpose = _purpose(str(w.get("whenToUse") or w.get("title") or "").strip().replace("\n", " "))
        tag = "  ◀ EN PANTALLA" if widl in opened else ("  · usado hace poco" if widl in recent else "")
        if _phone is not None and widl in opened:   # V2-903: a phone shows ONE app — no full-screen toggle there
            tag = "  ◀ DELANTE (teléfono)" if widl == _phone else "  · detrás, oculta (teléfono)"
        elif widl and widl == maxw:
            tag += " · A PANTALLA COMPLETA ahora (para salir: fullscreen_widget, es un interruptor)"
        # V2-761 — WHOSE card it is. «¿Qué apps tengo customizadas?» got «las personalizadas no me salen en la
        # lista que veo»: the fact existed (`registry.origin_of`, the fork's `forked_from`) and never reached the
        # model. Costs bytes only on the rows that ARE custom.
        if w.get("forked_from"):
            tag += " · custom (su copia de la de sistema)"
        elif _registry_origin(w) == "user":
            tag += " · custom (creada por él)"
        row = f"- {wid} — {purpose}{tag}"
        # Declared actions (names only, inline): the vocabulary referenced by the widget_data tool. Payload shapes
        # are omitted; the model infers them from the tool example, and agenda.data/refs normalize values (V2-026).
        acts = w.get("actions")
        if isinstance(acts, dict) and acts:
            row += "  · datos: " + ", ".join(_offered_action_names(acts))
        lines.append(row)
        if widl in named and widl not in opened and isinstance(acts, dict) and (f := _payload_keys(acts, every=True)):
            lines.append(f"  [{wid}] campos: {f}")   # V2-879: the card his words name, its acts' declared slots
        for _rule in (wrules.get(widl) or [])[:3]:
            lines.append(f"  [{wid}] regla del operador: {_rule[:120]}")
        # USAGE: V2-027 tersening had removed this entirely. A real 2026-07-23 bug with an open YouTube widget
        # lacked the "starts muted, use unmute/volume_up" hint, so the smaller model could not infer which action
        # solved the audio issue and escalated to regenerate the widget. Only for open widgets, using the same
        # criterion as items/coach; no prompt cost when not on screen.
        if widl in opened:
            lines += _on_screen_lines(wid, w)

    # Live items + coach: only for open widgets; TODAY's agenda with the card closed too (V2-668b) — `_live_lines`.
    lines += _live_lines(cat, opened, _named(picked))

    # HIDDEN CATALOG (V2-085): the list above is a top-K, not the inventory. Saying this matters for two opposite
    # and real reasons: without the notice, the model denies capabilities that do exist when we merely did not list
    # them; with the notice but without the escape hatch, it would invent ids. The escape hatch is that
    # `show_widget`/`widget_data` resolve the name server-side against the full catalog (`runtime.identify`), so
    # passing the operator's words is enough.
    if hidden > 0:
        lines += ["", f"(La lista es un EXTRACTO: hay {hidden} widgets más que no caben aquí. Si el operador nombra "
                      "uno que no ves, NO digas que no existe ni inventes un id: llama a show_widget / widget_data "
                      "con el NOMBRE tal y como él lo dijo — se resuelve contra el catálogo completo. Si ni así "
                      "sabes cuál es, PREGÚNTALE.)"]

    out = "\n".join(lines)
    if stats is not None:
        stats.update(sel_stats)
        stats["sz_widgets"] = len(out)
    return out


def _on_screen_lines(wid, w: dict) -> list[str]:
    """What a card ON SCREEN adds to its row: its declared usage, and its actions' payload keys (V2-838)."""
    usage = str(w.get("usage") or "").strip()
    acts = w.get("actions")
    fields = _payload_keys(acts) if isinstance(acts, dict) else ""
    return ([f"  [{wid}] {usage}"] if usage else []) + ([f"  [{wid}] campos: {fields}"] if fields else [])


def _payload_keys(acts: dict, *, every: bool = False) -> str:
    """The declared payload KEYS of each offered action — `criteria: changes·excluded` — for a card ON SCREEN only
    (V2-838). The turn that writes an op on the card he is looking at composes its payload from what it is shown, and
    a key it never saw is a field it never fills: «evita Flexicar» reached the sheet as a `changes` sentence because
    the `excluded` field existed only in the manifest. Keys, never values or prose: the declared field is the
    mechanism. Their own line, so no key can be read as part of an action's NAME. Only the actions whose manifest
    declares a `how` — the card's own statement that a field carries a contract the name does not show — because the
    line is paid on every turn the card is on screen (the everyday screen has a ceiling).

    `every` (V2-879): EVERY offered act's keys, for the card his words NAME this turn and that is not on screen. The
    row named the act only (`set`) and the model filled it in its own vocabulary — `{"minutes": 10}` on a timer that
    reads `seconds`, 4 of 4. Every card's keys on every turn measured +917 tokens; this way an idle turn pays 0."""
    from . import actions as wactions
    out = []
    for name, spec in acts.items():
        spec = spec if isinstance(spec, dict) else {}
        pay = spec.get("payload") if isinstance(spec.get("payload"), dict) else {}
        if pay and (every or spec.get("how")) and spec.get("internal") is not True and spec.get("row_verb") is not True \
                and not wactions.is_work(spec, name):      # work is named, never filled, by the manager (C16)
            out.append(f"{name}: {'·'.join(pay)}")
    return " ; ".join(out)


#: the longest an action's `hint` may be: a few words of what it does, read beside its name (CRIT-K7)
HINT_MAX = 60


#: the mark of an action that is WORK (`actions.is_work`): the manager names it, its fields are never offered, and
#: `start_task` takes it with his words (C16)
WORK = "(task)"

#: `screen=EVERY_SCREEN`: every offered action, whatever screen it is declared `on`
EVERY_SCREEN = "*"


def screens_of(spec) -> tuple[str, ...]:
    """The screens an action is declared `on` (`"on": ["chats", …]`, values of the widget's `state.report.screen`
    enum); () = global, offered from any screen."""
    on = spec.get("on") if isinstance(spec, dict) else None
    return tuple(str(s) for s in on) if isinstance(on, list) else ()


def _offered_action_names(acts: dict, *, hints: bool = False, screen: str | None = EVERY_SCREEN) -> list[str]:
    """The declared action names the model is OFFERED, each marked when it asks first — or when it is WORK (`WORK`,
    `actions.is_work`: a task the manager names and `start_task` takes whole, C16). An op the card fires by
    itself (`"internal": true`) is never named: the model must not call it, and naming it costs every turn.

    An op whose only object is a row the card holds for his word (`"row_verb": true`, e.g. opening or dropping a
    held draft) is not named here either: that row reaches every turn with its own verbs while it exists
    (`nucleo/pending_work`), and without the row the op has nothing to act on.

    `screen` splits by where an action is declared `on`: `EVERY_SCREEN` = all of them; None = the globals only (the
    prefix's index); a screen the widget reports = the globals plus that screen's. Only what is OFFERED changes: the
    act's door takes any declared action from any screen.

    `hints`: each name with its declared `hint` — what it does in a few words, so a name that reads like a screen act
    (`reset`, `close`, `clear`) is not lost to closing the widget. Only for a widget named or on screen."""
    from . import actions as wactions
    names = []
    for name, spec in acts.items():
        spec = spec if isinstance(spec, dict) else {}
        if spec.get("internal") is True or spec.get("row_verb") is True:
            continue
        on = screens_of(spec)
        if on and screen != EVERY_SCREEN and screen not in on:
            continue
        mode = wactions.classify(spec, name)
        mark = WORK if wactions.is_work(spec, name) else "(confirmar)" if mode == wactions.CONFIRM else ""
        hint = str(spec.get("hint") or "").strip()[:HINT_MAX] if hints else ""
        names.append(f"{name}{mark}" + (f" ({hint})" if hint else ""))
    return names


def offered_by_screen(acts: dict, *, hints: bool = False) -> dict[str, list[str]]:
    """Every offered action grouped by where it is offered: `"any"` (the globals), then each declared screen — what
    `read_widget` answers, so a screen act is reachable from any screen once the model asks for the widget."""
    out = {"any": _offered_action_names(acts, hints=hints, screen=None)}
    for spec in acts.values():
        for s in screens_of(spec):
            if s not in out:
                out[s] = [n for n in _offered_action_names(acts, hints=hints, screen=s) if n not in out["any"]]
    return {k: v for k, v in out.items() if v}


#: how much of a widget's mission its line in the index carries — the names of its actions are never cut
INDEX_MISSION = 70
#: what the whole index may cost (est. tokens, `fast_client.est_tokens`). Measured 2026-11-21 on the shipped catalogue:
#: 17 widgets, 288 offered actions, 1,218 with the names folded by their first word (1,312 written out). A widget or an
#: action that pushes it past is a defect of size: fold more, never cut a name — raise it only with the cause beside it
INDEX_MAX_TOKENS = 1_300


def index(mission_chars: int = INDEX_MISSION) -> list[str]:
    """THE index of what the widgets can do, one line per widget of the catalogue, by id: «id — mission · actions:
    <every GLOBAL action it OFFERS>» — the names `_offered_action_names(screen=None)` gives (never an internal op,
    never a row's verb, never one declared `on` a screen: those reach the model with the widget in front, FRONT, or
    when it reads the widget, `read_widget`), whole and none left out, never written by hand. Both catalogues read it:
    the conversation's prefix and the worker's widgets family. Byte-stable while no widget changes (sorted by id, and
    no screen read), so the provider caches it."""
    out = []
    for w in sorted((w for w in runtime.catalog() if w.get("id")), key=lambda w: str(w["id"])):
        wid = str(w["id"])
        mission = _purpose(str(w.get("whenToUse") or w.get("title") or "").strip().replace("\n", " "), mission_chars)
        acts = (runtime.get(wid) or {}).get("actions")
        names = ([n.replace("(confirmar)", "") for n in _offered_action_names(acts, screen=None)]
                 if isinstance(acts, dict) else [])
        out.append(f"{wid} — {mission}".rstrip(" —") + (f" · actions: {grouped(names)}" if names else ""))
    return out


def grouped(names: list[str]) -> str:
    """Action names written once each, those that share a first word folded under it — «add_{meeting,reminder}» —
    in the order they are declared: the same names, whole, for fewer tokens (never cut, never one left out). A bare
    name stays its own item."""
    heads: dict[str, list[str]] = {}
    for n in names:
        head, sep, tail = n.partition("_")
        heads.setdefault(f"{head}_" if sep and tail else n, []).append(tail if sep and tail else "")
    return ", ".join(h if tails == [""] else (h + tails[0] if len(tails) == 1 else f"{h}{{{','.join(tails)}}}")
                     for h, tails in heads.items())


def for_brain() -> str:
    """Compact capabilities brief injected into the assistant on connect (and persisted intent in MEMORY.md).

    LEGACY (V2-027): the FlashBrain turn prompt now uses the terser `for_prompt(open_ids)`. This fuller view still
    feeds the kickoff brief of the OTHER brains (`voice/engine/pipeline/agent.py`, duo/hermes path)."""
    lines = [TAG_PROTOCOL, "", "Available widgets:"]
    for w in runtime.catalog():
        lines.append(f"- {w.get('id')}: {w.get('title','')} — {w.get('whenToUse','')}")
    actions_brief = _actions_brief()
    if actions_brief:
        lines += ["", "ACCIONES POR WIDGET (para la tool `widget_data` — usa widget_id + action EXACTOS; TODAS las "
                  "haces TÚ: (directa)=al instante · (confirmar)=hazla pero pregunta primero. [entre corchetes] = "
                  "cómo conducir el widget · 'items ahora' = qué existe, referéncialo por lenguaje en `item`):",
                  actions_brief]
    # Live snapshot from any widget that exposes coach context (today: the agenda) so the bot can coach on it.
    try:
        from .agenda import data as agenda
        ctx = agenda.coach_context()
        if ctx:
            lines += ["", "AGENDA CONTEXT (for coaching, if the user goes there):", ctx]
    except Exception:
        pass
    return "\n".join(lines)


def _front_on_phone():
    """The app in front of the phone this turn runs on («» on its home), or None off a phone (V2-903)."""
    try:
        return __import__("nucleo.canvas_focus", fromlist=["x"]).phone_front()
    except Exception as e:  # noqa: BLE001 — unread: the desktop's labels, as before
        return __import__("loguru").logger.debug(f"widgets.brief: the phone's front app unread: {e!r}")


def _registry_origin(w: dict) -> str:
    """`builtin` | `user` for one catalogue row — the registry's own rule, read lazily (registry imports runtime)."""
    try:
        from . import registry as _registry
        return _registry.origin_of(w)
    except Exception:  # noqa: BLE001 — an unreadable origin simply adds no mark
        return "builtin"


def for_prompt_split(open_ids=None, recent_ids=None, query: str = "", stats: dict | None = None) -> tuple[str, str]:
    """`for_prompt` cut in two for the provider's prefix cache (V2-889 F1): `(shelf, state)`.

    The SHELF is byte-identical from turn to turn: the first `MAX_WIDGETS` of the catalogue in CATALOGUE order, each
    row its mission, its custom mark and its action names — no «on screen», no «named», no items. Before, the
    per-turn order (open → named → recent → fill) and the tags lived in the same rows, so naming a card or opening one
    rewrote the middle of the system message and the provider re-read everything after it, tools included.

    The STATE is what is true THIS turn, written as facts about rows the shelf already carries: which cards are on
    screen, full screen, named in his sentence or used lately; a promoted card the shelf does not list (with its
    mission and actions, so the model can still route to it); the slots of the card he names, his notes for a card
    in play, an open card's usage, its live items, today's agenda. Same content as `for_prompt`, other place."""
    from . import refs, selection  # noqa: F401 — refs read by `_live_lines`
    opened = {str(w).strip().lower() for w in (open_ids or []) if str(w).strip()}
    try:
        catalogue = [w for w in runtime.catalog() if w.get("id")]
    except Exception:
        catalogue = []
    shelf_ws = catalogue[:selection.MAX_WIDGETS]
    on_shelf = {str(w.get("id")).strip().lower() for w in shelf_ws}
    sel_stats: dict = {}
    picked = selection.candidates(query, open_ids, recent_ids, stats=sel_stats)
    in_play = [p for p in picked if p.get("reason") != selection.FILL]

    def _row(w) -> str:
        wid = w.get("id")
        purpose = _purpose(str(w.get("whenToUse") or w.get("title") or "").strip().replace("\n", " "))
        tag = (" · custom (su copia de la de sistema)" if w.get("forked_from")
               else " · custom (creada por él)" if _registry_origin(w) == "user" else "")
        row = f"- {wid} — {purpose}{tag}"
        acts = w.get("actions")
        if isinstance(acts, dict) and acts:
            row += "  · datos: " + ", ".join(_offered_action_names(acts))
        return row

    shelf = ["Widgets del canvas (id — para qué; acciones = data-ops que haces TÚ con widget_data, nunca escalas). "
             "Para una orden de widget cuyo objetivo NO sea inequívoco, prefiere «EN PANTALLA», luego «usado hace "
             "poco»:"] + [_row(w) for w in shelf_ws]
    hidden = max(0, len(catalogue) - len(shelf_ws))
    if hidden:
        shelf += ["", f"(La lista es un EXTRACTO: hay {hidden} widgets más que no caben aquí. Si el operador nombra "
                      "uno que no ves, NO digas que no existe ni inventes un id: llama a show_widget / widget_data "
                      "con el NOMBRE tal y como él lo dijo — se resuelve contra el catálogo completo. Si ni así "
                      "sabes cuál es, PREGÚNTALE.)"]

    wrules: dict = {}
    maxw = ""
    try:
        from memory import api as _memapi
        maxw = str(((_memapi.state() or {}).get("maximized_widget") or "")).strip().lower()
        import rules.notes as _rnotes
        ids_in_play = {str(p["w"].get("id") or "").lower() for p in in_play}
        wrules = {w: n for w, n in _rnotes.by_widget().items() if w in ids_in_play}
    except Exception:
        pass
    state: list[str] = []
    _phone = _front_on_phone()
    for p in in_play:
        w = p["w"]
        wid = w.get("id")
        widl = str(wid or "").strip().lower()
        tag = {"open": "◀ EN PANTALLA", "named": "lo nombra en su frase", "recent": "usado hace poco"}.get(
            p.get("reason"), "")
        if _phone is not None and widl in opened:   # V2-903: a phone shows ONE app — no full-screen toggle there
            tag = "◀ DELANTE (teléfono)" if widl == _phone else "detrás, oculta (teléfono)"
        elif widl and widl == maxw:
            tag += " · A PANTALLA COMPLETA ahora (para salir: fullscreen_widget, es un interruptor)"
        state.append((_row(w) if widl not in on_shelf else f"- {wid}") + f"  {tag}")
        acts = w.get("actions")
        if p.get("reason") == "named" and widl not in opened and isinstance(acts, dict) and (
                f := _payload_keys(acts, every=True)):
            state.append(f"  [{wid}] campos: {f}")
        for _rule in (wrules.get(widl) or [])[:3]:
            state.append(f"  [{wid}] regla del operador: {_rule[:120]}")
        if widl in opened:
            state += _on_screen_lines(wid, w)
    state += _live_lines([p["w"] for p in picked], opened, _named(picked))
    if stats is not None:
        stats.update(sel_stats)
        stats["sz_widgets"] = sum(len(x) + 1 for x in shelf) + sum(len(x) + 1 for x in state)
    head = ["Widgets en juego este turno (filas del catálogo de arriba):"] if in_play else []
    return "\n".join(shelf), "\n".join(head + state).strip()


def _named(picked) -> list[str]:
    """The apps this turn names (an open one the phrase also names, or one named and not open)."""
    from . import selection
    return [str(p["w"].get("id") or "") for p in picked if p.get("named") or p.get("reason") == selection.NAMED]


def _live_lines(cat: list[dict], opened: set[str], named=()) -> list[str]:
    """Live items of the OPEN cards and the agenda's context — the per-turn tail `for_prompt` writes (V2-889)."""
    from . import refs, state_render
    lines: list[str] = []
    # V2-884: the ONE state line of each open app that declares one, digest or not — its report, never its order
    states = state_render.lines([w.get("id") for w in cat if str(w.get("id") or "").strip().lower() in opened], named)
    if states:                  # the legend reads the marks: a block that is only `state unreported` has none to read
        lines += [""] + [state_render.LEGEND] * any(not s.endswith(": state unreported") for s in states) + states
    item_lines: list[str] = []
    for w in cat:
        wid = str(w.get("id") or "").strip().lower()
        if wid not in opened:
            continue
        try:
            digest = refs.prompt_digest(w.get("id"))
            if digest:
                item_lines.append(f"- {w.get('id')} (contenido en pantalla):\n{digest}")
                continue
            items = refs.items_line(w.get("id"))
            if items:
                item_lines.append(f"- {w.get('id')}: {items}")
        except Exception:
            pass
    if item_lines:
        lines += ["", "items ahora (de lo ABIERTO — referéncialos por lenguaje natural en `item`, no inventes ids):"]
        lines += item_lines
    try:
        from .agenda import data as agenda
        if "agenda" in opened:
            ctx = agenda.coach_context()
            if ctx:
                lines += ["", "AGENDA (abierta) — contexto de coaching:", ctx]
        else:
            today = agenda.today_line()
            if today:
                lines += ["", today]
    except Exception:
        pass
    return lines
