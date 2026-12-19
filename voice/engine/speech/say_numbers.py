"""Render complete figures at the last TTS boundary. Never rewrite a transcript or a tool argument."""
from __future__ import annotations

import re

from i18n import quantities
from voice.engine.speech import say_names


def _figures(text, lang, fmt):
    # Match the entire field before parsing, so an address or identifier cannot donate a numeric suffix.
    symbols = re.escape("".join(fmt["symbols"]))
    separators = re.escape(fmt["group"] + fmt["decimal"] + quantities.SPACES)
    pattern = (rf"(?<![\w.,:/#−+%-])([+−-]?)(?:([{symbols}])\s?([+−-]?))?"
               rf"(\d+(?:[ {separators}]\d+)*)(?:\s?([{symbols}]))?(?![\w:/-]|[.,]\d)")

    def render(match):
        sign, before, inner, raw, after = match.groups()
        unit = before or after or ""
        # Only a unit makes ordinary spaces evidence of grouping in prose.
        if len(match[0]) >= _MAX_HOLD or (" " in raw and not unit):
            return match[0]
        groups = sum(raw.count(sep) for sep in fmt["group"] + quantities.SPACES)
        if (sign and inner) or (before and after) or (not unit and groups > 1):
            return match[0]  # Multiple bare groups could be a telephone number.
        whole, sep, fraction = raw.partition(fmt["group"])
        # Preserve the voice's short foreign decimal reading only where grouping is impossible.
        if sep and fraction.isdigit() and len(fraction) <= 2 and whole.isdigit():
            raw = whole + fmt["decimal"] + fraction
        try:
            return (sign or inner or "") + quantities.spoken(quantities.parse(raw, lang), lang, unit)
        except ValueError:
            return match[0]

    return re.sub(pattern, render, text)


def speakable(text: str, lang: str) -> str:
    """The spoken form of `text`. An unknown language still gets the NAMES pass (see below)."""
    if not text:
        return text
    from voice import speech as _speech        # demo pass 109, S4: nothing bracketed as an instruction is spoken
    text = _speech.drop_directives(text)
    # Names first, and that order is load-bearing: a release name is full of digit runs («2026.1080p»,
    # «AAC5.1») that the figure regexes would otherwise be handed as if they were money.
    try:
        text = say_names.speakable_names(text)
    except Exception:
        pass
    try:
        fmt = quantities.convention(lang)
        return _figures(text, lang, fmt) if fmt else text
    except Exception:  # Never lose the reply to a broken language pack.
        return text


_MAX_HOLD = 24  # Includes one space of lookahead for a trailing unit or another group.


def _cut(buf: str, lang: str):
    """Hold only a possible figure, including its identifier boundary, until the next chunk."""
    from voice import speech as _speech
    d = _speech.directive_head(buf)
    cut = d if d is not None else len(buf)
    overflow = False
    fmt = quantities.convention(lang)
    if fmt:
        symbols = re.escape("".join(fmt["symbols"]))
        separators = re.escape(fmt["group"] + fmt["decimal"] + quantities.SPACES)
        tail = (rf"(?:[{symbols}]\s?)?\d+(?:[ {separators}]\d+)*"
                rf"(?:[{separators}]|(?:\s?[{symbols}])?\s?)$|[{symbols}]\s?$")
        m = re.search(tail, buf)
        if m and m.start() <= cut:
            cut = m.start()
            if cut and buf[cut - 1] in "+−-":
                cut -= 1
            overflow = len(buf.rstrip().rstrip(fmt["decimal"] + fmt["group"])) - cut >= _MAX_HOLD
        # A split just after a prefix must not turn a version or reference into a standalone amount.
        if m or buf.endswith(("-", "+", "−", "#", "/", ":")):
            while cut and len(buf) - cut < _MAX_HOLD and not buf[cut - 1].isspace():
                cut -= 1
    name = say_names.hold_start(buf)
    if name is not None:
        cut = min(cut, name)               # the EARLIER hold wins: whatever is still growing must stay whole
    return cut, overflow


def safe_cut(buf: str, lang: str = "en") -> int:
    cut, overflow = _cut(buf, lang)
    return len(buf) if overflow else cut


async def stream(source, lang: str):
    """Wrap an async iterable of text chunks, yielding their spoken form."""
    tail = ""
    literal = False
    fmt = quantities.convention(lang)
    separators = fmt["group"] + fmt["decimal"] + quantities.SPACES + " " if fmt else ""
    async for chunk in source:
        buf = tail + (chunk or "")
        # A separator belongs to the oversized field only between digits.
        # Keep at most that one character until the next chunk settles the boundary.
        if literal:
            end = 0
            while end < len(buf):
                if buf[end].isdigit():
                    end += 1
                elif buf[end] in separators and end + 1 < len(buf) and buf[end + 1].isdigit():
                    end += 2
                else:
                    break
            if end:
                yield buf[:end]
            buf = buf[end:]
            if not buf or (len(buf) == 1 and buf in separators):
                tail = buf
                continue
        cut, literal = _cut(buf, lang)
        out, tail = buf[:cut], buf[cut:]
        if out:
            yield speakable(out, lang)
        if literal:
            held = tail[-1] if tail[-1] in separators else ""
            yield tail[:-1] if held else tail
            literal = tail.rstrip()[-1] not in fmt["symbols"]
            tail = held
    if tail:
        yield speakable(tail, lang)


def tts_node_speaking_figures(agent, default_node, text, model_settings, lang: str):
    """Drop-in for `Agent.tts_node`: same node, fed text a person would read out loud."""
    return default_node(agent, stream(text, lang), model_settings)
