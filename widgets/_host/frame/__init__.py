"""The document a widget's view runs in: one, whole, with one script allowed by its hash, and nothing it can ask of the network.

The script is the lock, the kit, the widget's modules and the host's side inside the frame, joined. The document goes in a frame
of the host's own (`OUTER`), because where a frame may go to is decided by the policy of the one that holds it, and the app's page
holds players that need theirs open.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
from pathlib import Path

from widgets._host import schema as S
from widgets._host.folder import VIEW
from widgets._host.js import tokens

HERE = Path(__file__).parent
_CLOSED = "default-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'; "


class CannotJoin(Exception):
    pass


def _module(source: str) -> tuple[str, list[str], list[str]]:
    """`(body, imports, exports)`: a module as the inside of a function. The gate already knows it is one that can be joined."""
    t, out, at, imports, exports = tokens(source), [], 0, [], []
    for i, k in enumerate(t):
        if k.kind != "name" or k.at < at or i and t[i - 1].text == ".":
            continue
        if k.text == "import" and t[i + 1].text == "{":
            end = next(j for j in range(i, len(t)) if t[j].kind == "text")
            names = [x.text for x in t[i + 2:end - 2]]
            imports.append(t[end].text)
            given = " ".join(names).replace(" as ", ": ").replace(" , ", ", ")
            out += [source[at:k.at], "const {" + given + "} = $m[" + json.dumps(t[end].text) + "]"]
            at = t[end].end
        elif k.text == "export":
            name = next(x for x in t[i + 1:] if x.kind == "name" and x.text not in ("async", "function", "const", "let", "class"))
            exports.append(name.text)
            out.append(source[at:k.at])
            at = t[i + 1].at
    return "".join([*out, source[at:]]), imports, exports


def _join(sources: dict[str, str]) -> str:
    """Every module after those it imports, each in a function of its own."""
    done: list[str] = []
    text: list[str] = []

    def add(name: str, above: tuple[str, ...]) -> None:
        if name in done:
            return
        if name in above:
            raise CannotJoin(f"`{name}` imports itself, by way of {', '.join(above)}")
        body, imports, exports = _module(sources[name])
        for source in imports:
            path = source if source in sources else (source.removeprefix("./") if name == VIEW else "view/" + source.removeprefix("./"))
            add(path, (*above, name))
            body = body.replace("$m[" + json.dumps(source) + "]", "$m[" + json.dumps(path) + "]")
        done.append(name)
        text.append(f"$m[{json.dumps(name)}] = (() => {{\n{body}\nreturn {{{', '.join(exports)}}}\n}})()\n")

    for name in ("inside", VIEW):
        add(name, ())
    return "".join(text)


def _own(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def _safe(script: str) -> str:
    """What would end the script or open a comment of the document, written so that it does neither."""
    return script.replace("</script", "<\\/script").replace("</SCRIPT", "<\\/SCRIPT").replace("<!--", "<\\!--")


def documents(view: dict[str, str]) -> dict[str, str]:
    """`view`: the widget's `view.js` and `view/*.js`, by name. The two documents: `inner`, the widget's, and `outer`, the host's own
    that holds it, passes the port on once and runs nothing of the widget."""
    joined = _join({"kit": _own("kit.js"), "inside": _own("inside.js"), **view})
    script = _safe(f'"use strict"; (() => {{\n{_own("lock.js")}\nconst SIZES = {json.dumps(S.SIZES)}, $m = {{}}\n{joined}\n'
                   f'$m["inside"].start($m[{json.dumps(VIEW)}].render)\n}})()')
    passes = _own("outer.js")
    return {"inner": _whole([script], f"<style>{_own('kit.css')}</style>", f'<div id="root"></div><script>{script}</script>'),
            # a document written in another obeys the policy of both, so this one also names the widget's script
            "outer": _whole([passes, script], f"<style>{_FILLS}</style>", f"<script>{passes}</script>")}


_FILLS = "html,body,iframe{margin:0;border:0;width:100%;height:100%;display:block;overflow:hidden;background:transparent}"


def _whole(scripts: list[str], head: str, body: str) -> str:
    allowed = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'" for s in scripts)
    policy = f"{_CLOSED}script-src {allowed}; style-src 'unsafe-inline'; img-src blob:"
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{html.escape(policy)}">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">{head}</head><body>{body}</body></html>')
