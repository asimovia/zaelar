# The first run — what happens between opening Zaelar and it speaking your language

*Mechanism, public: what is described here is what the code does, which is what somebody self-hosting needs.*

A brand-new install has no language, no voice, no memory and no idea where to put a file. This document is
the whole ceremony in order, what gates each step, and the two rules that shaped it.

## The two rules

1. **Nothing speaks before a language is chosen.** Greeting in a default language and asking out loud which
   language you want would make the one sentence a person might not understand the one asking which language
   they understand. The voice session still starts (the microphone has to be live
   to hear a spoken answer); it simply says nothing until a language exists.
2. **Nobody is asked what the deployment already knows.** Whether this process runs on somebody's
   laptop or on a hosted Machine is readable (`config/profiles.deployment()`); which providers it uses comes
   from the canonical model table (`config/models.default.json`). Neither is a question for a person who has
   not even chosen a language yet.

## The sequence

```
boot ─► voice session starts, SILENT ─► language picker (blocking) ─► lock
                                                                      │
                        ┌─────────────────────────────────────────────┤
                        ▼                                             ▼
              bundle + alias pack generate            step two: where your files go
              (instant for en/es)                     (self-host only · skippable)
                        └─────────────────┬───────────────────────────┘
                                          ▼
                              the veil lifts, and it greets you
                                     in your language
```

### 1 · The gate

`i18n/init/detect.should_detect()` is True only while `stt_language` is empty in `config/settings.json`. It
is what the frontend asks through `GET /api/i18n/state` (`chosen: false`) and what the voice pipeline asks
before deciding whether to greet. One fact, one place — which is also why a factory reset has to clear that
key for the ceremony to run again (`config/settings.factory_reset`).

### 2 · The picker

`frontend/app/components/LanguageOnboarding.js`, over `i18n/catalog.py`. It carries **no words of ours**: a
mark of a person speaking says what the screen is for, and each row is a flag plus the language's own native
name — the only label its speaker is guaranteed to read. Forty languages; the two the repo SHIPS (`en`, `es`,
= `i18n.runtime.PRESET`) are pinned on top, because choosing one of those is instant and everything else pays
a generation. Typing filters the rows. A spoken answer also works: the microphone is live and the server
classifies it like any turn.

### 3 · The lock

`i18n/init/detect.lock(code, onboarding=True)` persists the language through `config.settings.update()` — the
ONE seam, which is also what realigns the TTS voice (below) — sets the memory's canonical language, emits an
SSE `language/detected` event carrying a handful of ALREADY-TRANSLATED strings (`_priority_translate`), then
generates the full UI bundle and, for a non-preset language, the widget alias pack.

### 4 · Step two: where your files go

Self-host only (`GET /api/library/base` → `can_choose`); a hosted Machine's Volume is the storage and is
never asked. It runs *while* the bundle generates, so the wait is spent on a question instead of a spinner,
and its words arrive already translated with the event above.

The validator is the interesting part. `library/paths.resolve()` refuses absolute paths on purpose —
everything reaching it comes from magnet payloads, model output and query strings. This step needs to ACCEPT
one, so it is a **second door with a different provenance** (a person, on their own machine, once) and its own
`library/paths.check_base()`, which refuses rather than repairs:

| refused | reason |
|---|---|
| a relative path | `not_absolute` — never silently reinterpreted as relative to something |
| a folder that does not exist | `missing` — "I'll create it for you" turns a typo into a tree nobody meant |
| the filesystem root, or `$HOME` itself | both are "the whole machine" |
| a system directory | checked on the RESOLVED path, so a symlink cannot smuggle one past |
| a folder this process cannot write to | `not_writable` |

`library/folder_dialog.py` opens the OS picker where one can be drawn (macOS `osascript`, Linux
`zenity`/`kdialog`, Windows `FolderBrowserDialog`) and answers `unavailable` where it cannot — headless, a
container, SSH. The typed path goes through the same validator, so nothing depends on which door was used.
The step is skippable, the choice is undoable (an empty value restores the default), and `base()`
re-validates on every read: an unplugged disk falls back to the workspace instead of writing into nowhere.

**The veil is held BEFORE the language POST, not after it.** For a preset language (en/es) the engine has
nothing to generate, so its `ready` lands while the click's POST is still in flight. Held only after the POST,
the close would already be scheduled and the folder step would flash for a second and go. The delayed close
also re-checks the holds when it fires.

### 5 · The voice

`config/settings.update()` realigns `assistant_voice` whenever the language moves and the current voice is
not right for it, for whichever TTS provider is live:

- **Kokoro** — the language catalog's native voices (`voice/engine/core/langs.py`).
- **ElevenLabs** — `voice/engine/speech/elevenlabs_voices.py`: the account's own voices plus the Voice
  Library filtered to that language (`/v1/shared-voices?language=…`), natives first, multilingual ones kept
  last so a language with no native voice can still speak. Cached on disk with a 7-day TTL; the network is
  never touched on a turn.
- **Cartesia** — genuinely multilingual: one voice speaks every catalog language, so nothing is realigned.

The question asked is `voices.voice_is_aligned(provider, voice, lang)`, which is **not** "is it in the list":
the ElevenLabs list deliberately keeps fallbacks, so a Castilian voice IS in the English list and a
membership check would find it and change nothing.

**One pinned default per shipped variant.** Picking «the first native voice with the region's accent» in the
API's own order would let the default drift — the Voice Library is sorted by *trending* and re-fetched weekly.
The default is therefore a table, `elevenlabs_voices._PINNED`, chosen against the live library as one coherent
set: middle-aged male, CONVERSATIONAL use case, native to the variant, each synthesis-tested.

| Variant | Voice | Id | Source |
|---|---|---|---|
| en-US | Eric — «Smooth, Trustworthy» | `cjVigY5qzO86Huf0OWal` | premade (every account) |
| en-GB | George — «Warm, Captivating» | `JBFqnCBsd6RMkjVDRZzb` | premade (every account) |
| es-ES | Martin Osborne — «Round and Polished», dialogue | `LlZr3QuzbW4WrPjgATHG` | Voice Library |
| es-419 | Mauricio — «Neutral Spanish, calm and conversational» | `94zOad0g7T7K4oa7zhDq` | Voice Library |

A bare code (`en`, `es`) means its first variant. The pinned rows are always first in `for_language()`, so a
pinned voice is never «not on today's list». The accent-preference rule stays as the fallback for a language
without a pin. Changing a default is editing this table; the operator's own choice in the ⚙ always wins.

**The prewarmed TTS is re-pointed when the session starts.** The TTS is built in `prewarm`, in the idle worker,
before any language exists, and the session reuses it. On a first run the language can be locked before any
session exists for `live_tts.apply_voice` to reach, so `agent.py` calls `live_tts.apply_current()` right after
`attach` — the session always speaks with the voice of the current state.

**The ⚙ says what each voice is**: `voices.describe_voice()` → «Eric · English (US) ♂», with the variant's
native name from the picker catalog — a bare name would hide the voice's accent.

### 6 · The greeting — the presentation, said once

Nothing is spoken at the lock (V2-765: no language, no agent): the lock lifts the gate, the voice session starts, and
its kickoff is the first thing heard. `first_air.decide_kickoff` decides whether a session greets at all (the voice
process asks the body for the same decision) and its text is ONE i18n note, `kickoff_prompt`, read through
`i18n/kickoff.py` (`first_air.greeting_prompt`) — a system note, never his words.

**What the first turn SAYS is the PRESENTATION** (`nucleo/self/presentation.py`, V2-929, INI-080): POINTS of
content, owed to the turn's model as an instruction and told in its own words, never a text to read out. While points
are owed, the conversation manager carries a PRESENT block in its state (`nucleo/conversation_host/memory_read.py`):
the declared frame, the opener while nothing was presented, and each owed point by id and content.

- **The points** are declared once in the genome, `nucleo/genesis.json › persona.presentation.points` (an id and what
  to convey): who it is; that its name and voice are his to change; that it listens all the time but **word
  activation** makes it answer only when called by name; that it answers to one person; and his name — that one with
  `unless: operator_name`, so it is told already when his name is known.
- **The only fixed text** is the opener, one per language pack: `i18n/genesis/<lang>/voice.json › introduction.opener`
  («¡Hola! Soy {name}.»), with `{name}` the agent's current name. **The engine itself puts it in front of the first
  reply that presents** (`presentation.present`, called where the model's `reply` is read), so it always goes first. It
  is also the start of the model's OWN message: while it is owed the `reply` order offers `opener` right after `lang`
  and before `text`, a field whose only values are the opener in each language, so the model writes its first words
  and `text` goes on from them in the same generation — a prefill of the order's arguments does not exist on a
  function-calling provider, so the field order is the continuation. What the model wrote there is only its lead-in: the
  opener composed into the text is always the engine's, in the language of the reply and held by the in-flight guard
  (a second reply composed before the first sounds does not greet again). When his name is already in his state the opener is its
  `opener_named` variant («¡Hola, {user}! Soy {name}.»): it greets him by his name, so no greeting is left for the model
  to add after it.
- **Offered, not chosen.** The block offers only the next `max_points_per_reply` owed points in the genome's order
  (`persona.presentation`, data), so the model cannot skip the same one every turn and a reply is never the whole speech.
- **Counted by what was said.** For each point it tells, the model names in `reply.told` its id and `said`: the exact
  words of its reply that carry it. A point counts only if it was offered, and its `said` passage SOUNDED (is inside
  what was heard): an id with words the reply does not hold, or a passage that was cut, counts nothing and the point
  stays owed. The opener counts when it sounded. `intro_told` (the ids) always rides `intro_presentation_said`, so an
  install that only said the opener is never mistaken for one from before this mechanism (flag, no told ids: it owes
  nothing). With nothing owed left the introduction is over (`intro_done`). All of these are agent-side keys in
  `config/settings.json`: a reset that starts the relationship over presents it again.

A first turn that is not a kickoff (a typed line was waiting) answers first and presents itself in
the same turn.

### 7 · The name

An agent nobody named goes by the genome's catalogue (`nucleo/genesis.json › persona`, read by `genome/persona.py`):
`name` maps a language to its default and `*` to every other one — «Johnny» for all of them today, chosen for how it
sounds in English and Spanish, not its spelling. `heard_as` lists the spellings a recogniser writes for it («Jonny»,
«Yoni»…); while that is the name each of them is a wake word, on the server's gate (`voice/attention._wakewords`) and
on the browser's cheap ear (`wakeword.js`, from `GET /api/settings › wake_names`). «zaelar» stays a wake word after any
name. The memory never stores the default as a choice: a name he gives (`state.assistant_name`) always wins.

## What any reset puts back

After a reset or a from-scratch initialisation the agent starts running: orb listening, microphone on, speaker
on and wake-word activation off — whatever they were before. Three places hold those switches, and every reset — not only «start from zero» — resets all three:

| Switch | Lives in | Reset by |
|---|---|---|
| ⏻ power | `sys_kv` `run:state` | `scripts/reset-memory.sh` step 5b, every run |
| attention mode / window (wake word) | `config/settings.json` | `config.settings.reset_switches()` (key dropped → default `always`) |
| mic/speaker mute, orb dock, layout | the browser's `localStorage` | `first-run.js::takeoverOnReset` — the reset bumps a wipe epoch; each shell sweeps our namespace once per epoch and reloads |

After the language is chosen the engine emits `run start` with `src: "language"` and the shells unmute. The bus
payload is FLAT (`observer.emit` merges `extra` into the event), so `sse.js::field()` reads the flat field —
a reader looking for `d.extra.src` would never find it and leave the mic and speaker muted.

## Outside the first run

- **Choosing a profile.** The deployment decides it. The panel is still reachable from the TopBar's 🧭 for someone who
  deliberately wants to move their models onto their own machine.
- **Credentials.** They live in the ⚙, under the connector that needs them, at the moment it is connected —
  not in front of somebody who has not seen the product yet.

## Tests

| node | what |
|---|---|
| 8.5 | the deployment picks the profile; the bare-boot voice stack matches the model table |
| 8.6 | nothing speaks before a language is chosen; the catalog; the voice follows the language |
| 8.7 | where the agent's files live — the validator, the endpoints, the cloud refusal |
| 4.162 | the picker and the folder step, RENDERED |
| 3.236 | the presentation, said once per install, ES and EN |
| 2.1795 | the default name from the catalogue, and its STT spellings as wake words |
