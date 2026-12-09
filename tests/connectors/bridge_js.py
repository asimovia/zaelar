"""The WhatsApp bridge (Node, `connectors/whatsapp/bridge/`) as the tests read it.

`source()` is all of its own code, comments stripped, so a test pins a seam wherever the module that owns it
lives. `call()` runs one exported function of a bridge module that imports nothing but other plain modules
(`ids.js`), so a rule is tested by running it, not by reading it.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess

from connectors.whatsapp import bridge_proc

BRIDGE = pathlib.Path(bridge_proc.__file__).parent / "bridge"


def raw() -> str:
    return "\n".join(f.read_text(encoding="utf-8") for f in bridge_proc.source_files())


def source() -> str:
    return re.sub(r"//[^\n]*", "", raw())


def module(name: str) -> str:
    return re.sub(r"//[^\n]*", "", (BRIDGE / name).read_text(encoding="utf-8"))


def between(src: str, start: str, end: str) -> str:
    i = src.index(start)
    return src[i:src.index(end, i + len(start))]


def call(module_name: str, fn: str, args_list: list) -> list:
    """`fn(*args)` for each args in `args_list`, run by node against the bridge module; the results, as JSON."""
    url = (BRIDGE / module_name).resolve().as_uri()
    script = (f"import {{ {fn} }} from {json.dumps(url)};\n"
              f"console.log(JSON.stringify({json.dumps(args_list)}.map((a) => {fn}(...a))));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)
