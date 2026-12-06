"""The retriever's channels: scoring constants, the lanes, vector / paraphrase / FTS search, RRF and recency."""
import math
import os
import re
import struct

from .. import db as _db

# Score weights (tunable per profile).
ALPHA = 0.45   # semantic relevance (fusion)
BETA = 0.25    # recency
GAMMA = 0.20   # importance
DELTA = 0.10   # use weight
RRF_K = 60
RECENCY_HALFLIFE_DAYS = 7.0

# Candidate pool BEFORE RRF (V2-031 T2: 40 → 100). The reranker only cross-encodes its own `top_n` after fusion,
# so a wider pool gives RRF more surface without making the cross-encoder dearer.
POOL_K = int(os.getenv("ZAELAR_RETRIEVER_POOL_K", "100"))

_FTS_TOKEN = re.compile(r"\w+", re.UNICODE)


def _pack(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def _fts_query(prompt: str) -> str:
    """Free prompt → a safe FTS5 query: an OR of tokens with PREFIX STEMS (no syntax errors).

    Spanish is highly inflected and the writer canonicalises person/tense («estoy aprendiendo» → «aprende»), so the
    query's exact token misses the stored one. Content tokens (≥5) are cut to 6 chars + `*` («aprend*» matches
    aprende/aprendiendo/aprender). It only widens the FTS channel; RRF + the vector channel keep precision.
    Stopwords and very short tokens are dropped (a `de*` would match everything)."""
    return " OR ".join(f"{t}*" if stem else f'"{t}"' for t, stem in _terms(prompt))


def _terms(prompt: str) -> list[tuple[str, bool]]:
    """The query's content terms, by the ONE rule the lexical channel matches with: (6-char stem, True) for a token of
    5 or more, (token, False) for one of 3–4; stopwords and shorter tokens out."""
    return [(t[:6], True) if len(t) >= 5 else (t, False) for t in _FTS_TOKEN.findall(prompt.lower())
            if t not in _FTS_STOP and len(t) >= 3]


def vectors_of(ids) -> dict[int, list[float]]:
    """The stored vectors of these rows, by id (a row with none is left out): to score them against another text."""
    db, out = _db.get_db(), {}
    if not db.vec_available:
        return out
    for i in ids:
        row = db.query_one("SELECT embedding FROM vec_memories WHERE memory_id = ?", (int(i),))
        if row and row["embedding"]:
            out[int(i)] = list(struct.unpack(f"{len(row['embedding']) // 4}f", row["embedding"]))
    return out


def lexical_share(prompt: str, text: str) -> float:
    """How much of the query a row holds, by the lexical channel's own terms: the share of them it matches (0–1)."""
    terms = _terms(prompt)
    if not terms:
        return 0.0
    words = _FTS_TOKEN.findall(str(text or "").lower())
    return sum(any(w.startswith(t) if stem else w == t for w in words) for t, stem in terms) / len(terms)


# ES/EN stopwords (function words + META recall verbs, not content), kept out of FTS.
# ⚠️ The recall verbs («recuerdas», «dime», «sabes») are META, not the fact sought: unfiltered, «recuer*» matches
# every «recuérdame…» in the store and BURIES the real answer.
_FTS_STOP = frozenset(
    "de la el los las un una unos unas y o a en con por para del al es son era mi mis tu tus su sus me te se "
    "lo le nos os que qué cual cuál como cómo donde dónde cuando cuándo mas más pero si sí no ni ya "
    "va van voy vas vais esta estan están estoy estas estás estamos ando anda andas hay ha han he has "
    "recuerdas recuerda recuérdame recuerdame acuerdas acuerda acuerdo dime dímelo sabes cuéntame cuentame "
    "cuenta quién quien qué hago hice había tengo tienes tuve algún alguna algo cosa "
    "the of to in on at is are was for and or my your his her remember recall tell know what did do i you "
    # V2-865: the rest of the English function words — «from», «that», «which» were terms of a recall query and
    # outranked the one turn that carried the answer.
    "from that this these those which with have has had been were they them then than also just into some "
    "about would could should will shall there their here where when who whom whose how why not but if so as "
    "be am an it its our ours we us he him she hers me mine said says say want wants wanted need needs "
    # V2-865 (second cut): the words of a REFERENCE to the conversation — «I asked you earlier today», «the request
    # from some messages ago» — point at the exchange, not at what it was about; left in, they crowned the turns
    # ABOUT the earlier request (the complaint) over the one turn that answered it (measured 2026-11-09).
    "ask asked asks told earlier today yesterday tonight before ago request requested mention mentioned "
    "explain explained talked talking spoke speaking discussed conversation message messages turn turns "
    "minute minutes hour hours time again "
    "pedí pedido pediste dije dijiste dijo antes hoy ayer anoche hace comenté comentaste hablamos hablábamos "
    "conversación mensaje mensajes minutos horas rato explicado contado pregunté otra vez".split()
)


# ── LANES (V2-802 T-03) ──────────────────────────────────────────────────────────────────────────────────
# Inbound messages (`kind='msg'`: what OTHER people wrote) and the operator's own memory are two questions; in one
# pool the inbox wins by volume. The lane is applied INSIDE each channel (a top-K the inbox already filled cannot
# be fixed by filtering afterwards), and `all` never fuses them: own lane first, then the message lane.
#   · `own`      — everything except inbound messages (the operator-fact recall: turn recall, worker dossier).
#   · `messages` — only inbound messages.
#   · `all`      — own lane, then message lane; a message never outranks an own row.
#   · `record:<kind>` — only the entries of one declared record kind (`memory.record_kinds`, INI-084): one row per
#     record a piece keeps (a person of his address book, …). Thousands of them would win every own recall by volume,
#     so they are out of `own` and `all` and are read only by the caller that asks about those records.
#   · `dialogue` — only the literal dialogue (`kind='conv'`, one row per turn, prompt composer F4): found by meaning,
#     never competing with his facts — out of `own` and `all`, read by the caller that asks what was SAID.
LANE_OWN = "own"
LANE_MESSAGES = "messages"
LANE_ALL = "all"
LANE_DIALOGUE = "dialogue"
#: The kinds that are NOT the operator's own memory: each has a lane of its own.
_LANE_KIND = {LANE_MESSAGES: "msg", LANE_DIALOGUE: "conv"}
_VEC_LANE_OVERFETCH = 4     # vec0 KNN cannot take a JOIN (see vec_search_paraphrases): over-fetch, then filter


def _lane_sql(lane: str, col: str = "kind") -> str:
    """The SQL condition that keeps a row in `lane` ('' for `all`). One home for the rule, read by every channel."""
    from .. import record_kinds
    if lane == LANE_OWN:
        return f"{col} NOT IN ({', '.join(repr(k) for k in _LANE_KIND.values())}) AND {record_kinds.not_entry_sql(col)}"
    if lane in _LANE_KIND:
        return f"{col} = '{_LANE_KIND[lane]}'"
    if record_kinds.lane_kind(lane):
        return f"{col} = '{record_kinds.lane_kind(lane)}'"
    return ""


#: The stamp the door for writes from OUTSIDE his turn (`remember_external`) puts on `meta.source`: a worker's.
OUTSIDE_SOURCE = "worker:"


def his_word_sql(col: str = "kind", meta: str = "meta") -> str:
    """A row that is HIS word: in his own lane (no message he received, no dialogue row, no piece's entry) and not
    written by a worker. The one rule for what may speak as him; the writer asks it of a row before it exists.
    Not covered yet: a widget's tick (`TickCtx.remember`: kind `note`, his lane, no source) and the open API mode
    (`ZAELAR_MEM_API_OPEN`, source `local`) still read as his."""
    src = f"COALESCE(CASE WHEN json_valid({meta}) THEN json_extract({meta},'$.source') END, '')"
    return f"{_lane_sql(LANE_OWN, col)} AND {src} NOT LIKE '{OUTSIDE_SOURCE}%'"


def is_his_word(kind: str, meta) -> bool:
    """`his_word_sql` asked of one row's kind and meta, so the writer and the readers never hold two rules."""
    import json
    from .. import db as _db
    m = meta if isinstance(meta, (str, type(None))) else json.dumps(meta, ensure_ascii=False)
    return bool(_db.get_db().query(f"SELECT 1 FROM (SELECT ? AS kind, ? AS meta) WHERE {his_word_sql()}", (kind, m)))


def _keep_lane(pairs: list[tuple[int, float]], lane: str, k: int) -> list[tuple[int, float]]:
    """Filter a ranked (id, score) list to `lane`, keeping its order, capped at `k`."""
    cond = _lane_sql(lane)
    if not cond or not pairs:
        return pairs[:k]
    ids = [p[0] for p in pairs]
    ph = ",".join("?" * len(ids))
    keep = {r["id"] for r in _db.get_db().query(f"SELECT id FROM memories WHERE id IN ({ph}) AND {cond}", ids)}
    return [p for p in pairs if p[0] in keep][:k]


def vec_search(query_vec: list[float], k: int = POOL_K, lane: str = "all") -> list[tuple[int, float]]:
    db = _db.get_db()
    if not db.vec_available:
        return []
    try:
        fetch = k if lane == "all" else k * _VEC_LANE_OVERFETCH
        rows = db.query(
            "SELECT memory_id, distance FROM vec_memories WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
            (_pack(query_vec), fetch),
        )
        return _keep_lane([(r["memory_id"], r["distance"]) for r in rows], lane, k)
    except Exception:
        return []


def vec_search_paraphrases(query_vec: list[float], k: int = POOL_K, lane: str = "all") -> list[tuple[int, float]]:
    """V2-031 T2: `vec_search()` over `vec_paraphrases`, mapped back to the REAL `memory_id` via `paraphrase_index`.
    A paraphrase is never a result by itself — one more ranked list for `rrf()`, so a pill matched by its own
    vector AND a paraphrase accumulates both signals."""
    db = _db.get_db()
    if not db.vec_available:
        return []
    try:
        # sqlite-vec needs the `LIMIT`/`k=?` ON the KNN query itself — a JOIN in the same query breaks the KNN plan
        # (`OperationalError: A LIMIT or 'k = ?' constraint is required`). Two steps: bare KNN, then map ids.
        hits = db.query(
            "SELECT id, distance FROM vec_paraphrases WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
            (_pack(query_vec), k if lane == "all" else k * _VEC_LANE_OVERFETCH),
        )
        if not hits:
            return []
        pids = [h["id"] for h in hits]
        placeholders = ",".join("?" * len(pids))
        rows = db.query(
            f"SELECT id, memory_id FROM paraphrase_index WHERE id IN ({placeholders})", pids)
        mid_by_pid = {r["id"]: r["memory_id"] for r in rows}
        return _keep_lane([(mid_by_pid[h["id"]], h["distance"]) for h in hits if h["id"] in mid_by_pid], lane, k)
    except Exception:
        return []


def fts_search(prompt: str, k: int = POOL_K, lane: str = "all") -> list[tuple[int, float]]:
    from .. import record_kinds
    record_kinds.fresh(lane)
    db = _db.get_db()
    if not db.fts_available:
        return []
    q = _fts_query(prompt)
    if not q:
        return []
    try:
        cond = _lane_sql(lane, "m.kind")
        if cond:
            # The lane goes INSIDE the top-K: FTS5 ranks in the same query as the JOIN, so the K slots are spent
            # on rows of this lane only.
            rows = db.query(
                "SELECT f.rowid AS rowid, bm25(fts_memories) AS rank FROM fts_memories f "
                f"JOIN memories m ON m.id = f.rowid WHERE fts_memories MATCH ? AND {cond} ORDER BY rank LIMIT ?",
                (q, k),
            )
        else:
            rows = db.query(
                "SELECT rowid, bm25(fts_memories) AS rank FROM fts_memories "
                "WHERE fts_memories MATCH ? ORDER BY rank LIMIT ?",
                (q, k),
            )
        return [(r["rowid"], r["rank"]) for r in rows]
    except Exception:
        return []


def rrf(*ranked_lists: list[tuple[int, float]], k: int = RRF_K) -> dict[int, float]:
    """Reciprocal Rank Fusion. Each list is ordered best→worst; the score is Σ 1/(k+rank)."""
    scores: dict[int, float] = {}
    for lst in ranked_lists:
        for rank, (mid, _) in enumerate(lst, start=1):
            scores[mid] = scores.get(mid, 0.0) + 1.0 / (k + rank)
    return scores


def _recency(last_access: int | None, now: int) -> float:
    if not last_access:
        return 0.0
    days = max(0.0, (now - last_access) / 86400.0)
    return math.pow(2.0, -days / RECENCY_HALFLIFE_DAYS)
