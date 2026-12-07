"""memory/schema — central memory DDL (V2-002), one `zaelar.db` file.

Mirrors `.meshkore/docs/architecture/zaelar-memory.md §Schema SQLite`. The virtual tables (`vec_memories` =
sqlite-vec vec0, `fts_memories`/`fts_tasks` = FTS5) are only created when the extension is available on the
connection; `db.py` decides what to create and tracks the version in `PRAGMA user_version`.

  memories.py  the memory proper: state, pills, edges, episodic, journal, sys_kv, vault, paraphrases, vec/FTS
  ledgers.py   process state that is never a pill: playbook routes, tasks (errands among them), notices, push devices
"""
from .ledgers import (  # noqa: F401
    FTS_TASKS, NOTICES, NOTICES_INDEXES,
    PUSH_DEVICES, TASK_ARTIFACTS, TASKS, TASKS_INDEXES, TASKS_STATUS_COLUMNS, TASKS_V9_COLUMNS, TASKS_V11_COLUMNS,
    TASKS_V13_COLUMNS, TASKS_V13_INDEXES, TASKS_V14_COLUMNS,
    PLAYBOOK_ROUTES, PLAYBOOK_ROUTES_INDEXES, CONV, TASK_THREADS, TASK_THREADS_INDEXES,
)
from .memories import (  # noqa: F401
    EDGES, EDGES_INDEXES, EMBED_DIM, EPISODIC, FTS_MEMORIES, JOURNAL, MEMORIES, MEMORIES_INDEXES, MEMORIES_V2_COLUMNS,
    MEMORIES_V2_INDEXES, MEMORIES_V5_COLUMNS, MEMORIES_V5_INDEXES,
    MEMORIES_V16_COLUMNS, MEMORIES_V16_INDEXES, EDGES_V16_COLUMNS, PARAPHRASE_INDEX, PARAPHRASE_INDEXES, STATE,
    SYS_KV, VAULT_META, VAULT_SECRETS, vec_memories_ddl, vec_paraphrases_ddl,
)

# Schema version. Bump it when adding/altering tables and add the migration in db.py. Every step is additive
# (IF NOT EXISTS, or an idempotent ALTER checked against `PRAGMA table_info`).
#   v2 (V2-013)  the memory is a PILL: `slot` (canonical key for exact supersede/dedup) + `meta` (free JSON).
#   v3 (V2-060)  the secret vault: `vault_meta`, `vault_secrets` (the value opaque, the label a normal pill).
#   v4 (V2-031)  write-time paraphrase index: `paraphrase_index` + `vec_paraphrases`, keyed by a SYNTHETIC id
#                (a pill may need N vectors, `vec_memories` allows 1); the retriever maps hits back to `memory_id`.
#   v5 (V2-111)  explicit bi-temporal: `valid_at` + `invalidated_at` (set ONCE). `updated` cannot say when a row
#                was invalidated — reinforcement and level promotion touch it too.
#   v6 (V2-242)  background pills renamed in place to carry their author in the slot (`<widget>:…`, from
#                `meta.widget`): supersede is by EXACT slot, so an old-shape slot would never be replaced.
#   v7 (V2-728)  the TASK is the unit: `tasks` + `task_artifacts` + `fts_tasks` replace five partial stores.
#   v8 (V2-776)  a worker's live state, durable (`TASKS_STATUS_COLUMNS`).
#   v9 (V2-776)  the circuit's verdict per row (`TASKS_V9_COLUMNS`).
#   v10 (refactor2710-11) a request the distiller stored as `result` is relabelled `request`: a result is only
#                the circuit's verdict. Selected by provenance (`meta.path='llm'`), never by wording.
#   v11 (V2-851) a task row carries what it waits for and how it resumes (`TASKS_V11_COLUMNS`).
#   v12 (V2-941) the conversation & turn manager's rows, `conv_rows` + `conv_meta` (`CONV`), its own thread's only.
#   v13 (INI-078) the orchestrator: a task of the queue names its owner, priority and position (`TASKS_V13_COLUMNS`).
#   v14 (INI-078 #5) how long an open task lives (`TASKS_V14_COLUMNS`); an ended one is archived in place.
#   v15 (INI-078 C7) an errand with a third party is a task of the queue (`owner='errand'`): `errands` rows become
#                `tasks` rows, `errand_threads` becomes `task_threads`; the old tables are kept as `*_v14` for one
#                release (`memory/migrate_errands.py`), never dropped in this step.
#   v16 (INI-084 step 1) an entry's interval (`starts`, `ends`, `clock`) and who vouches for an edge (`edges.by`).
SCHEMA_VERSION = 16

BASE_DDL = [STATE, MEMORIES, *MEMORIES_INDEXES, EDGES, *EDGES_INDEXES, EPISODIC, JOURNAL, SYS_KV,
            VAULT_META, VAULT_SECRETS, PARAPHRASE_INDEX, *PARAPHRASE_INDEXES,
            PLAYBOOK_ROUTES, *PLAYBOOK_ROUTES_INDEXES,
            TASKS, TASK_ARTIFACTS, *TASKS_INDEXES, TASK_THREADS, *TASK_THREADS_INDEXES,
            NOTICES, PUSH_DEVICES, *NOTICES_INDEXES, *CONV]
