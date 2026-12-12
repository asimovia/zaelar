"""The ear: ONE arbiter decides when the person finished an intervention. Pure: no clock, no I/O.

A voice intervention moves open → (tentative ↔ extended) → closed, or → incomplete / discarded. It CLOSES only when
three things hold at once: the provider's end of turn (`EotHint(end)`), full coverage (every provider turn assigned
to it has its final, I2) and the watermark past the voice's last fall — so the last words cannot still be on their
way. Or, past the cap, with full coverage: the cap counts from the voice's fall, or from the provider's end when the
voice never fell, or — with neither — from the last word heard (from the onset if there was none), so an open voice
always ends: with words it closes or is incomplete, without any it is discarded. Never by two detectors agreeing with
each other: an eager hint only makes it TENTATIVE, and a tentative intervention is not delivered to anyone.

Without coverage at the cap, or with a stream that stopped beating — no message ARRIVED for `stall_ms` after his
voice fell (a late provider is not a stopped one; under his voice the voice process says it, as a gap — not on the
stand-in, where the cap and `intervention_max_ms` bound it) — it is INCOMPLETE: the run asks for the end. An
intervention also has a maximum length (`intervention_max_ms`, from its onset, never reset by words): past it, what was heard is delivered
incomplete (`too_long`) — a background that never stops talking cannot keep a turn open.

The ear does not tell speakers apart; it guarantees what happens around another voice. If the voice is still UP when
the provider ends its turn (a rise with no fall since), there is no «caught up»: the intervention closes on the end and
its coverage, and in the same step the next one is born there — the manager sees a voice open on that device right
after the close, which is what the publication hold needs. A rise that comes while an end is pending (the watermark
not yet past the fall) is the same: the person goes on, the next intervention starts at that rise. Words of a later
provider turn — or late words of a turn whose intervention ended — are the open successor's, never the ended one's. A
successor that falls before `min_voice_ms` with no word was no voice: discarded at once, not at the cap.

The intervention is the unit: once it ended, nothing reopens it. Voice that follows is ANOTHER intervention, which
`amends` the previous one when we have not spoken since; the manager decides whether the two travel together.

Out: the person's entries for the inbox (`user.utterance` — whole, or incomplete with what was heard — and
`user.text`), and two facts for the manager: `Onset` (a voice opened: the control lane) and `VoiceDiscarded`.
"""
from __future__ import annotations

from dataclasses import dataclass

from conversation import envelopes as E
from conversation.config import Config
from conversation.ear import signals as S
from conversation.ear.spans import Spans
from conversation.ear.typed import phrase, submit
from conversation.telemetry import Emitter
from conversation.types import Channel, Coverage, EnvelopeKind, Ids, IvState
ID_PREFIXES = {"iv_": "legacy: an entry (a counter, deterministic for replay)"}  # its ids' kinds (runtime_ids)

OPEN_STATES = (IvState.OPEN, IvState.TENTATIVE)
ENDED_STATES = (IvState.CLOSED, IvState.INCOMPLETE)


@dataclass
class _Voice:
    endpoint: str
    iv: str | None = None
    state: IvState | None = None
    onset_ms: int = 0
    opened_ms: int = 0                  # when it was opened, on the ear's clock (its onset may be the earlier rise)
    eot_end_ms: int | None = None
    eot_prob: float | None = None
    fall_ms: int | None = None
    watermark_ms: int | None = None
    beat_ms: int | None = None              # when the provider's last message arrived, on the ear's clock
    expect: str | None = None
    amends: str | None = None
    previous: str | None = None             # the last intervention that ended with words, on this device
    heard_empty: str | None = None          # the intervention the provider heard whole with no word in it
    agent_spoke: bool = False               # we spoke after `previous` ended: what follows is new, not its amendment
    closed_ms: int = 0
    last_word_ms: int | None = None
    up: bool = False                        # a rise with no fall since: the voice is still sounding
    terminal: bool | None = None            # how the provider's last end closed its transcript
    reclaimed: str = ""                     # his words the guards had set aside, given back in front of this entry
    replaced: str = ""                      # …or the part of his words the guards keep (the rest was a control)
    successor: bool = False                 # born at a close with the voice still up (it may be no voice at all)
    pause_until: int | None = None          # the device's capture revive is waited for until then (`CapturePause`)


#: the guards' answer that gives his words back: `(RECLAIM, text)` — what they had set aside goes in front of this entry
RECLAIM = "reclaim"
#: …and the answer that keeps only part of them: `(REPLACE, text)` — the entry's words are that text (a stop said
#: with a question: the stop is his control, the question his words)
REPLACE = "replace"
#: …and a discard whose words must not be kept as they were said: `(DISCARD, reason, text)` — the discard keeps that text
DISCARD = "discard"
#: why a voice ended that means the provider or the line lost it, not that he said nothing
LOST_REASONS = ("stalled", "link_gap")


class Ear:
    def __init__(self, account: str, config: Config, emitter: Emitter, ids: Ids) -> None:
        self.account, self.cfg, self.em, self.ids = account, config, emitter, ids
        self.spans = Spans()
        self._voices: dict[str, _Voice] = {}
        self._now = 0
        #: the host's guards (`(endpoint, text) -> reason | None`), asked at EVERY close with words — the provider's end,
        #: the cap, too long, a stall: what they throw away is a discard with its reason, never his words (I4)
        self.guard = None

    # ── in ──────────────────────────────────────────────────────────────────────────────────────────────────────

    def feed(self, sig: S.Signal) -> list:
        out: list = []
        handler = getattr(self, f"_on_{type(sig).__name__}")
        handler(sig, out)
        return out

    def tentative(self, endpoint: str) -> tuple[str, str] | None:
        """What a voice the provider judges about to end has said so far — (intervention, its words) — or None when
        that voice is not TENTATIVE: read while he speaks (FOCUS), never delivered to anyone."""
        v = self._voices.get(endpoint)
        if v is None or v.state is not IvState.TENTATIVE or not v.iv:
            return None
        return v.iv, " ".join(w[0] for w in self.spans.words(v.iv))

    def _v(self, endpoint: str) -> _Voice:
        return self._voices.setdefault(endpoint, _Voice(endpoint))

    def _time(self, t: int) -> int:
        self._now = max(self._now, t)
        return self._now

    def _on_Tick(self, sig: S.Tick, out: list) -> None:
        t = self._time(sig.t_ms)
        for v in self._voices.values():
            self._judge(v, t, out)

    def _on_Watermark(self, sig: S.Watermark, out: list) -> None:
        v = self._v(sig.stream)
        t = v.beat_ms = self._time(sig.processed_through_ms)     # it arrived: the stream beats, however late it is
        v.watermark_ms = max(v.watermark_ms or 0, sig.processed_through_ms)
        self._judge(v, t, out)

    def _on_WordSpan(self, sig: S.WordSpan, out: list) -> None:
        v = self._v(sig.stream)
        t = v.beat_ms = self._time(sig.window[1])       # it arrived: a beat, before anything is judged on it
        self._judge(v, t, out)                  # time passed first: an intervention past its bounds ends before it
        v.watermark_ms = max(v.watermark_ms or 0, sig.window[1])     # could take words that came after them
        owner = self.spans.owner(sig.stream, sig.seq)
        if owner is None and sig.words:
            self._start(v, sig.words[0][1], out)
        elif owner is not None and (owner != v.iv or v.state not in OPEN_STATES) and sig.words:
            # a provider turn whose intervention already ended: what it delivered stays there. Only words PAST it are
            # new voice — they go to the open intervention of this device (a successor born at the close), or start
            # one; the same final delivered again brings nothing and changes nothing
            if not self.spans.brings_new(sig.stream, sig.seq, sig.words):
                self.spans.add(sig.stream, sig.seq, sig.revision, sig.final, sig.words, owner)   # its final, kept there
                self._judge(v, t, out)
                return
            self._start(v, t, out)
            self.spans.split(sig.stream, sig.seq, v.iv)
            owner = v.iv
        target = owner or v.iv
        if target is None:
            return
        grew = self.spans.add(sig.stream, sig.seq, sig.revision, sig.final, sig.words, target)
        if grew and target == v.iv:
            v.last_word_ms = t
            if v.state is IvState.TENTATIVE:
                self._state(v, IvState.OPEN, "extended", t, out)
        self._judge(v, t, out)

    def _on_VadEdge(self, sig: S.VadEdge, out: list) -> None:
        v = self._v(sig.endpoint)
        t = self._time(sig.t_ms)
        if sig.edge == "fall":
            v.fall_ms, v.up = sig.t_ms, False
            if (v.successor and v.state in OPEN_STATES and not self.spans.words(v.iv)
                    and sig.t_ms - v.onset_ms < self.cfg.min_voice_ms):
                self._discard_empty(v, t, out, reason="no_voice")     # born at a close, and it was the tail of it
                return
            self._judge(v, t, out)
        elif sig.echo_safe:
            v.fall_ms, v.up = None, True
            self._start(v, sig.t_ms, out)
            self._judge(v, t, out, rise=sig.t_ms)   # an end pending, the voice up again: close; the next one starts AT it

    def _on_EotHint(self, sig: S.EotHint, out: list) -> None:
        v = self._v(sig.stream)
        t = self._time(sig.t_ms)
        if v.state not in OPEN_STATES:
            return
        v.eot_prob = sig.prob
        if sig.kind == "eager" and v.state is IvState.OPEN:
            self._state(v, IvState.TENTATIVE, "tentative", t, out)
        elif sig.kind == "resumed" and v.state is IvState.TENTATIVE:
            v.eot_end_ms = None
            self._state(v, IvState.OPEN, "extended", t, out)
        elif sig.kind == "end":
            v.eot_end_ms, v.terminal = t, sig.terminal
        self._judge(v, t, out)

    def _on_PlaybackState(self, sig: S.PlaybackState, out: list) -> None:
        if sig.speaking:
            self._v(sig.endpoint).agent_spoke = True

    def _on_CapturePause(self, sig: S.CapturePause, out: list) -> None:
        v, p = self._v(sig.endpoint), self.cfg.patience_ms
        if sig.on:
            v.pause_until = sig.t_ms + p.get("capture", 0)
        elif v.pause_until is not None:            # back: his words come after the capture does — a short grace more
            v.pause_until = min(v.pause_until, sig.t_ms + p.get("capture_back", 0))
        self._judge(v, self._time(sig.t_ms), out)

    def _patience(self, v: _Voice, t: int) -> int:
        """What every bound that waits for the provider adds: the hint the turn declared, and the device's capture
        revive while it lasts (from the instant it was said, never longer, and a short grace once it is back)."""
        paused = self.cfg.patience_ms.get("capture", 0) if v.pause_until is not None and t < v.pause_until else 0
        return self.cfg.patience_ms.get(v.expect or "", 0) + paused

    def _on_ContextHint(self, sig: S.ContextHint, out: list) -> None:
        self._v(sig.endpoint).expect = sig.expect

    def _on_TypedSubmit(self, sig: S.TypedSubmit, out: list) -> None:
        out.append(submit(self, sig, self._time(sig.t_ms)))

    def _on_LocalPhrase(self, sig: S.LocalPhrase, out: list) -> None:
        out.append(phrase(self, sig, self._time(sig.t_ms)))

    def _on_LinkGap(self, sig: S.LinkGap, out: list) -> None:
        """Facts of this device were lost on the line: an intervention open there ends incomplete — never silently
        whole — and its run asks for it again. With nothing open, the hole is only said."""
        v = self._v(sig.endpoint)
        t = self._time(sig.t_ms)
        if v.state in OPEN_STATES:
            self._incomplete(v, t, "link_gap", out)
        else:                                       # nothing open: the hole is only said, never a second end
            self.em.emit("conv_ear", "gap", owner="ear", cause={"kind": "link"},
                         refs={"endpoint": sig.endpoint, "channel": "voice"}, trace=f"link:{sig.endpoint}:{t}",
                         reason="link_gap")

    def _on_Discard(self, sig: S.Discard, out: list) -> None:
        v = self._v(sig.endpoint)
        t = self._time(sig.t_ms)
        refs = {"endpoint": sig.endpoint, "channel": "voice"}
        if v.state in OPEN_STATES:
            refs.update(iv=v.iv)
            v.state = IvState.DISCARDED
            out.append(S.VoiceDiscarded(v.endpoint, v.iv, t, sig.reason))
        self.em.emit("conv_ear", "discarded", owner="ear", cause={"kind": "guard", "ref": sig.reason}, refs=refs,
                     trace=v.iv if refs.get("iv") else f"guard:{sig.endpoint}:{t}", text=sig.text, reason=sig.reason)

    # ── transitions ─────────────────────────────────────────────────────────────────────────────────────────────

    def _start(self, v: _Voice, t: int, out: list, *, successor: bool = False) -> None:
        """Voice begins: a NEW intervention, unless one is already open on this device."""
        if v.state in OPEN_STATES:
            return
        v.amends = v.previous if (v.previous and not v.agent_spoke) else None
        v.agent_spoke = False
        v.iv, v.state, v.onset_ms, v.successor = self.ids.new("iv"), IvState.OPEN, t, successor
        v.opened_ms = max(t, self._now)
        v.eot_end_ms = v.eot_prob = v.fall_ms = v.last_word_ms = v.terminal = None   # nothing of the previous one
        out.append(S.Onset(v.endpoint, t, v.iv, successor))
        self.em.emit("conv_ear", "onset", owner="ear", cause={"kind": "voice"}, refs=self._refs(v), t_onset_ms=t)
        self.em.emit("conv_ear", "opened", owner="ear", cause={"kind": "voice"}, refs=self._refs(v),
                     amends=v.amends)

    def _state(self, v: _Voice, state: IvState, label: str, t: int, out: list) -> None:
        v.state = state
        self.em.emit("conv_ear", label, owner="ear", cause={"kind": "provider"}, refs=self._refs(v),
                     eot_prob=v.eot_prob)

    def _judge(self, v: _Voice, t: int, out: list, rise: int | None = None) -> None:
        if v.state not in OPEN_STATES:
            return
        covered = self.spans.covered(v.iv)
        # a rise clears the fall: with the voice still up the end closes on its coverage (no watermark to wait for),
        # and the next intervention starts here (below)
        caught_up = v.fall_ms is None or (v.watermark_ms or 0) >= v.fall_ms
        wait = self._patience(v, t)
        cap = self.cfg.close_cap_ms + wait
        # the cap counts from the fall, else the provider's end, else the onset — never from before his last word
        anchor = max(next(x for x in (v.fall_ms, v.eot_end_ms, v.last_word_ms, v.onset_ms) if x is not None), v.last_word_ms or 0)
        if v.eot_end_ms is not None and covered and caught_up:
            self._close(v, t, "eot", out)
            if v.up:                            # born where the voice rose again, or here if it never fell
                self._start(v, t if rise is None else rise, out, successor=rise is None)
        elif t - v.onset_ms >= self.cfg.intervention_max_ms and self.spans.words(v.iv):
            self._incomplete(v, t, "too_long", out)          # never reset by words: a background cannot hold it open
            if v.up:
                self._start(v, t, out, successor=True)
        elif (v.heard_empty != v.iv and v.fall_ms is not None and not v.up and not self.spans.words(v.iv)
              and (v.watermark_ms or 0) >= v.fall_ms + self.cfg.empty_margin_ms):
            v.heard_empty = v.iv                    # the provider heard all of it and found no word: said once
            self.em.emit("conv_ear", "heard_empty", owner="ear", cause={"kind": "provider"}, refs=self._refs(v),
                         watermark_ms=v.watermark_ms, vad_fall_ms=v.fall_ms, t0_ms=v.onset_ms)
            if self.cfg.empty_discard:
                self._discard_empty(v, t, out)
        elif t - anchor >= cap:
            if not self.spans.words(v.iv):
                self._discard_empty(v, t, out)
            elif covered:
                self._close(v, t, "cap", out)
            else:
                self._incomplete(v, t, "no_final", out)
        elif (v.beat_ms is not None and not v.up
              and t - max(v.beat_ms, v.fall_ms or 0, v.opened_ms) >= self.cfg.stall_ms + wait):
            # no message ARRIVED since the last, the fall and the opening: the audio time it covers is latency (his
            # lossy line: the watermark 4-13 s behind, every intervention «stalled» 1 s in). No words: nothing to end.
            if self.spans.words(v.iv):
                self._incomplete(v, t, "stalled", out)
            else:
                self._discard_empty(v, t, out)

    def _utterance(self, v: _Voice, t: int, coverage: Coverage, reason: str | None = None) -> E.Envelope:
        words = self.spans.words(v.iv)
        text = " ".join(x for x in (v.reclaimed, v.replaced or " ".join(w[0] for w in words)) if x)
        v.reclaimed = v.replaced = ""
        body = E.UtteranceBody(v.iv, text, tuple(E.Span(*w) for w in words),
                               coverage=coverage, amends=v.amends, reason=reason,
                               terminal=v.terminal if coverage is Coverage.FULL else None)
        return E.make(EnvelopeKind.USER_UTTERANCE, body, producer=f"ear:{v.endpoint}",
                      producer_id=f"{v.iv}:{coverage}", account=self.account, onset_ms=v.onset_ms, sealed_ms=t,
                      channel=Channel.VOICE, endpoint=v.endpoint, refs=E.Refs(intervention_id=v.iv))

    def _guarded(self, v: _Voice, t: int, text: str, out: list) -> bool:
        why = self.guard(v.endpoint, text) if self.guard is not None and text.strip() else None
        if isinstance(why, tuple) and len(why) == 2 and why[0] == RECLAIM:
            v.reclaimed, why = str(why[1] or ""), None          # the host gives back what it had set aside
        elif isinstance(why, tuple) and len(why) == 2 and why[0] == REPLACE:
            v.replaced, why = str(why[1] or ""), None           # the host keeps only part of his words
        elif isinstance(why, tuple) and len(why) == 3 and why[0] == DISCARD:
            text, why = str(why[2] or ""), str(why[1] or "")    # thrown away, and kept only as the host gives it
        if why:
            self._on_Discard(S.Discard(v.endpoint, text, why, t), out)
        return bool(why)

    def _close(self, v: _Voice, t: int, by: str, out: list) -> None:
        if self._guarded(v, t, " ".join(w[0] for w in self.spans.words(v.iv)), out):
            return
        v.state, v.closed_ms, v.previous = IvState.CLOSED, t, v.iv
        words = self.spans.words(v.iv)
        out.append(self._utterance(v, t, Coverage.FULL))
        last = words[-1][2] if words else t
        self.em.emit("conv_ear", "closed", owner="ear", cause={"kind": "provider" if by == "eot" else "cap"},
                     refs=self._refs(v), closed_by=by, words=len(words), t0_ms=v.onset_ms, t1_ms=last,
                     watermark_ms=v.watermark_ms, vad_fall_ms=v.fall_ms, eot_prob=v.eot_prob,
                     wait_ms=t - (v.fall_ms or last))

    def _discard_empty(self, v: _Voice, t: int, out: list, reason: str = "no_words") -> None:
        """Voice rose and fell and no word came: nothing to answer, and the discard is an event (I4)."""
        v.state = IvState.DISCARDED
        out.append(S.VoiceDiscarded(v.endpoint, v.iv, t, reason))
        self.em.emit("conv_ear", "discarded", owner="ear", cause={"kind": "cap" if reason == "no_words" else "voice"},
                     refs=self._refs(v), text="", reason=reason)

    def _incomplete(self, v: _Voice, t: int, reason: str, out: list) -> None:
        """What the ear was hearing ends incomplete. With no word heard it is a discard (`no_words`) — unless his voice
        had lasted `lost_voice_ms` and a stall or a hole cut it: then he spoke and we lost it, and the entry goes on
        with no words, so the run tells him (it runs no model for it: B8e)."""
        text = " ".join(w[0] for w in self.spans.words(v.iv))
        lost = reason in LOST_REASONS and t - v.onset_ms >= self.cfg.lost_voice_ms
        if not text.strip() and not lost:          # a voice with no words is never an entry: a discard, with why (I4)
            v.state, v.closed_ms = IvState.DISCARDED, t
            out.append(S.VoiceDiscarded(v.endpoint, v.iv, t, "no_words"))
            self.em.emit("conv_ear", "discarded", owner="ear", cause={"kind": "no_words", "ref": reason},
                         refs=self._refs(v), text="", reason="no_words")
            return
        if self._guarded(v, t, text, out):
            return
        v.state, v.closed_ms, v.previous = IvState.INCOMPLETE, t, v.iv
        out.append(self._utterance(v, t, Coverage.INCOMPLETE, reason))
        self.em.emit("conv_ear", "incomplete", owner="ear", cause={"kind": "cap" if reason in ("no_final", "too_long")
                                                                   else "stall"},
                     refs=self._refs(v), text=text, reason=reason, watermark_ms=v.watermark_ms, vad_fall_ms=v.fall_ms)

    # ── out ─────────────────────────────────────────────────────────────────────────────────────────────────────

    def _refs(self, v: _Voice) -> dict:
        return {"iv": v.iv, "endpoint": v.endpoint, "channel": "voice"}

    def open_ids(self) -> set[str]:
        """The interventions this ear is still hearing (open or tentative)."""
        return {v.iv for v in self._voices.values() if v.state in OPEN_STATES and v.iv}

    def open_interventions(self) -> list[tuple[str, int, str]]:
        """(intervention, onset, device) of every open voice intervention."""
        return [(v.iv, v.onset_ms, v.endpoint) for v in self._voices.values() if v.state in OPEN_STATES and v.iv]

    def open_intervention(self, endpoint: str | None = None) -> tuple[str, int] | None:
        """(intervention, onset) of an open voice intervention — on that endpoint, or on any."""
        for v in self._voices.values():
            if v.state in OPEN_STATES and (endpoint is None or v.endpoint == endpoint):
                return v.iv, v.onset_ms
        return None
