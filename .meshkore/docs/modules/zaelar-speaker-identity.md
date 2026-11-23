# Speaker identity — knowing WHO is talking

**Mode: a speaker EMBEDDING, fail-open until calibrated.** The speaker identifier embeds every speech segment
(CAM++, in the browser), logs the cosine to the enrolled voice, and returns a verdict only once a threshold measured on
that device is set; until then every verdict is `unsure` and nothing is filtered.
This document describes the MECHANISM. Deployment-specific policy is out of scope here.

## Why it exists

The mic is always open and the room is not the operator. Knowing who is speaking addresses three problems:

1. **Accidental identity writes.** A third party saying *"no, I'm not Ricard, I'm Joan"* reaches the same
   write path as the operator. The existing protection (`nucleo/memory_agent/gates.py::_plausibility_demote`)
   is a PLAUSIBILITY guard keyed on a value contradiction, not on who spoke — it holds when a name is already
   established, but by design it does not apply to an empty profile (the guard returns early — "no conflict in
   an empty profile") or to an explicit correction (`ingest.py`'s `_is_corr` bypasses it). A speaker label is
   the discriminator that covers those cases.
2. **Room speech carrying a command** could otherwise reach the canvas fast-paths.
3. **A TV is a human voice.** Energy gates and noise suppression cannot separate it — only a voiceprint can.

## Architecture: the BROWSER carries the cost

The fingerprint is computed **client-side**; only a tiny verdict (a label plus scores) crosses to the
backend, never the audio to analyze. When the backend and the browser run on different machines this keeps
the per-session CPU off the server; in a local run it is one machine and the split costs nothing either way.

```
mic ──► AnalyserNode (audio.js, already owned by the visualiser)
          └─► AudioWorklet tap            ≈32 ms chunks at the context's rate
                └─► SpeakerID.tick()      ← rAF, browser: drains the chunks
                      ├─ energy Segmenter       (the LiveKit engine gives the client no VAD signal)
                      ├─ segment ≥ 0.6 s, ≤ 4 s → resample to 16 kHz (OfflineAudioContext)
                      ├─ fbank()                Kaldi log-mel, 80 bins, mean-normalised
                      ├─ CAM++ on onnxruntime-web → 512-d embedding, normalised
                      └─ classify() vs profiles {operator, known:<id>, …} by cosine → labelFor(threshold)
                            └─► onUtterance ──► api.clientLog("🎙️ speaker", …) ──► observability
                                            └─► voice-lock.verdict() ──► zaelar-speaker ──► voice/voice_lock.py
```

## Files

| File | Role |
|---|---|
| `frontend/app/lib/speaker-id.js` | Pure core (fbank, cosine profiles, verdict, segmenter) + the `SpeakerID` adapter (worklet tap, model) |
| `frontend/vendor/campplus/` | The model (int8 CAM++, gzipped, hash-pinned), its licence and `VENDORED_FROM.md` |
| `frontend/app/services/voice-lock.js` | The switch, the kept voice, the device's threshold and the calibration label |
| `frontend/app/services/session-lk.js` | `_startSpeakerShadow()` / `_stopSpeakerShadow()`, the rAF, the log |
| `voice/voice_lock.py` | The ear's decision, and `calibrate` — the threshold read from labelled sessions |
| `tests/browser/unit/voice/test_speaker_id_shadow.{mjs,py}` | Node **4.150** |

The pure half (`rmsOf`, `fbank`, `normalize`, `buildProfile`, `isProfile`, `matchScore`, `distancesTo`, `classify`,
`labelFor`, `Segmenter`) uses no browser globals and is driven from Node; `fbank` is checked against
kaldi-native-fbank's own numbers. The adapter is driven through a fake tap and a stand-in embedder; the model itself
is measured in a browser (below).

`frontend/app/lib/speaker-gate.js` is the predecessor from the legacy Pipecat path: still imported by the
legacy `session.js`, inactive on the LiveKit engine, where `session-lk.js::getGate()` returns `null`. It stays
in place because the legacy path still imports it.

## Multi-profile from the start

`classify(embedding, profiles)` scores against a MAP, not a single profile. The operator is one entry; household
voices become entries under `known:<id>`. A profile is the normalised mean of its enrolment embeddings, tagged with
the model (`kind`): a profile of another kind — the acoustic fingerprint this replaced (pitch, centroid, loudness) —
is not loaded, and the voice is learned again.

## The model

CAM++ from 3D-Speaker, trained on VoxCeleb, **Apache-2.0** (its model card); the sherpa-onnx export, quantised to int8
(8.9 MB; 4.96 MB gzipped, under the repository's file limit). Provenance, hashes and the quantisation in
`frontend/vendor/campplus/VENDORED_FROM.md`. It runs on the onnxruntime-web the page already loads for the VAD.

## Reading the shadow log

Rows arrive as observability `client` events labelled `🎙️ speaker`, one per speech segment:

| Field | Meaning |
|---|---|
| `verdict` | `enroll` · `unsure` (no threshold yet) · `operator` · `other` · `known:<id>` |
| `cos` | the cosine to the operator's voice, −1…1 — **the number a threshold is chosen from** |
| `calib` | the calibration label of the page (`alone` · `tv` · `both`), or null |
| `dur`, `ms`, `rms` | the segment's length (s), the model's time (ms), its loudness |

These ride as FIELDS of the event, not only in its `text`, because the log's privacy filter may rewrite the text.

Three more rows make *silence in the log* itself readable:

| Row | Says |
|---|---|
| `🎙️ speaker: armado` | the shadow started. **Its ABSENCE means the browser tab is running an older build** — the ES module is cached per page load, so a hard reload is required after any change here |
| `⚠️ speaker: no arrancó` | arming threw. It is logged explicitly rather than swallowed by a silent `catch`, so a module that failed to start is visible |
| `🎙️ speaker: modelo` | the model loaded: its size and load time (or, as `⚠️`, why it did not) |
| `🎙️ speaker: nivel` | one-shot ~25 s in: the loudest frame seen vs the segmenter's start floor. If `peak_rms` < `start_floor`, no segment can ever open on that mic and the calibration — not the code — is what needs changing |

So: no `armado` row → stale tab. `armado` but no verdicts → check the `nivel` row.

## Calibration — the threshold is measured, never assumed

A cosine means nothing until it is measured on that microphone and room, so the threshold is per DEVICE
(`localStorage.zaelar_spk_threshold`) and empty by default — and with none, every verdict is `unsure`, which the page
does not send: the ear admits every turn, as with no classifier.

1. **Learn the voice** in Settings › Voice › Voice recognition («Train my voice»), alone, in a quiet room.
2. **Record three labelled sessions** of a few minutes each, opening the app with `?spk_calib=alone` (the operator
   talks to the agent alone), `?spk_calib=tv` (the TV plays and nobody else speaks), `?spk_calib=both`. The label
   tags every segment's row; it is also the verdict sent while it is on (alone → his, tv → another voice, both →
   none), so the TV never reaches the brain while it is measured.
3. **Read the threshold**: `python -m voice.voice_lock calibrate [--hours 72]` reads the labelled rows of the session
   logs and proposes the cosine that keeps ≥ 98 % of his segments — only if at most 10 % of the TV's pass it, else it
   says the voices do not separate on that mic. It is set by opening the app once with `?spk_thr=<value>`
   (`?spk_thr=off` forgets it). Learning or forgetting the voice forgets the threshold with it (`saveProfile`,
   `forgetVoice`): a cosine measured against one voice means nothing against the next — calibrate again.

While a calibration label is open the lock button waits (grey) and its text says what the label does — under `tv`,
every voice is ignored, his too.

## Two things that must never happen, and how they are prevented

- **The agent's own voice must never be enrolled as the operator.** TTS comes out of the speakers and back
  into the mic; echo cancellation attenuates it and does not remove it. `SpeakerID.suppressed()` (wired to
  `store.botSpeaking()`) discards anything in flight and fingerprints nothing while zaelar talks.
- **The TV must never be learned as the operator.** A voice is learned only by «Train my voice» or under
  `?spk_calib=alone` — never under `tv` or `both` (`enrollAllowed`).
- **The model runs only where its verdict is read** (`session-lk.js::_speakerShadowOn`): a calibration page, a
  training, or «Stick to my voice» on with a threshold measured for the kept voice. Anywhere else no model is fetched
  and nothing is embedded — a device that never calibrates pays nothing.

## Cost

Measured in Chromium on an Apple-silicon laptop, onnxruntime-web 1.27 (wasm, one thread), 2026-11-22:

| | |
|---|---|
| Model on disk | 8,928,543 bytes inflated · 4,957,320 gzipped |
| Load (fetch + inflate + hash + session) | 785 ms cold from a local server, 243 ms warm |
| One segment | ≈ 100 ms per second of audio (1 s → 104 ms, 3 s → 306 ms, 4 s cap → ≈ 400 ms); fbank ≈ 2 ms/s |
| Separation on the release's test clips | same speaker 0.67–0.76, different ≤ 0.35 (identical to the Python run) |

The model runs once per segment, after it closes, off the audio thread; silence costs an RMS pass per chunk. A verdict
therefore lands ~0.3–0.7 s after the segment closes — a turn judged before it arrives has no verdict and enters.

## Design limits of single-track speaker identification

- **Continuous background speech** (a TV that never stops) means silence-based segment boundaries need not
  align with speaker changes.
- **One STT utterance can contain TWO speakers** — background speech and the operator's sentence can fuse
  into a single transcript. A per-utterance label cannot express that; overlapping speech is the hard case of
  any single-track approach.
- **The profile is per device** (kept in the browser); a re-learned voice moves every cosine, so a threshold is valid
  only for the enrolment it was measured against.
- **Auto-enrollment trusts whoever speaks first**, which is appropriate for shadow measurement.
- **Far-field and short utterances degrade any speaker verification**, which is why a hard voice-lock belongs
  behind an explicit opt-in, never a default.

## The interaction that matters for gating

`voice/attention.py::evaluate_content` short-circuits inside the active conversation window — *within the
window the turn is directed, full stop* (deliberate: it keeps the gate from going deaf mid-dialogue). So any
speaker check that is meant to gate must be consulted **before** that shortcut, or a perfect voiceprint would
still change nothing.

## «Only the operator» — the lock, on by default (2026-11-21)

The fingerprint now GATES, behind one switch kept per device (`services/voice-lock.js`, `hb_voice_lock`): ON by
default, off in Settings › Voice › Voice recognition or on the orb bar (the same setting). With it on, each segment's
verdict travels to the voice process (`zaelar-speaker`, with its distance to his voice) and the ear's guard asks
`voice/voice_lock.py` at every close (`nucleo/conversation_host/guards.py`), before any model:

- switch off, no voice learned yet (a first install, a reset), or NO verdict for the turn → it enters;
- a segment judged his → it enters; every verdict another voice → dropped. A «yes» to a draft said by voice crosses
  the same guard. Every close records the lock's reason with the verdicts and distances it read (`conv_ear`
  `voice_lock`), which is what a threshold is chosen from.

⚠️ **Failing closed is NOT on.** The acoustic descriptor this replaced put some of his own orders at a mean distance of
16 against 11 for the other voice, so no threshold separated them. The speaker embedding now behind `classify` gives
`unsure` until a threshold is calibrated (above); «no verdict → out» stays off until that threshold is measured and the
operator agrees.

The segmenter's start floor follows the voice (`Segmenter.tune`): half his learned loudness, else four times the
room's measured noise — never under 0.012 (a voiced frame) nor twice the noise, never over the old fixed 0.02, which
stands while neither is known. A fixed 0.02 never opened a segment on a quiet microphone, so his turns carried no
verdict at all.

His voice is learned by training it (the audit of INI-078 item 4 ended the auto-enrolment of an uncalibrated device;
only a `?spk_calib=alone` page still enrols by itself). Settings › Voice › Voice recognition holds the switch «Only my
voice | Everyone» — the orb bar's setting, applied at once — and the card of the learned voice (trained or not, and
since when) with ONE button, «Train my voice» / «Train again», plus a quiet «Delete my voice» asked first («Do you want
to delete your voice records?» → `forgetVoice`). The button opens a wizard in place of the page:

1. **The microphone.** If his mic switch is off, the first screen asks for it and turns it on (`mic.setMuted(false)`);
   with it on, this screen is skipped.
2. **The sentences** of the language pack (`config.voiceid.phrase_1…4`), listed.
3. **Ready, then each sentence.** The trainer reports `need: 0` until `SpeakerID.ready()` — the model loaded, the tap on
   the analyser and `READY_CHUNKS` (~1 s) of the room measured, after which the start floor follows the room. The page
   blinks «One moment…» and asks for nothing; nothing said meanwhile is enrolled (`isEnrollable` waits for it). Then
   «Now, say this sentence out loud», one sentence per enrolled segment, with step dots. The live microphone is drawn
   from the first second (a halo and a meter from `store.micLevel`). While it trains the AGENT IS PAUSED: the session
   parks its tap toward the voice process (`zaelar-tap` `parked`), so nothing he reads reaches STT or the brain, while
   the local analyser the fingerprint reads keeps hearing him. A sentence read with a long pause may count as two.
4. «I have your new voice» → «Save your new voice» (`keepTrained` → `saveProfile`, which voids the old threshold) or
   «Cancel and start again» (`discardTrained`: the candidate's `restore` gives the session's fingerprint the old voice
   back). Nothing is kept before Save; a timeout, a stop, or leaving the page keeps the old voice.

Measured 2026-11-23, Chromium on Apple silicon, the real CAM++ model and a silent source: ready in ~1.0 s (model 0.26–
0.46 s, the rest the room). The `🎙️ speaker: ready` row carries `ready_ms` and the tuned `start_floor`, and the level
row its `peak_rms`/`start_floor`, as fields. The words he reads are NOT highlighted as he says them: with the agent
paused no transcript reaches the page, and none is invented.

## Extension points

The design leaves room for: restricting writes to identity slots and `state` to the operator's voice, a
persisted known-voices file with a presence line, enrollment gated on directed turns or an explicit one-time
ceremony.
