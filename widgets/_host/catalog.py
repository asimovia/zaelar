"""The platform's capabilities a widget may name: connectors, host parts, the kit and `host`. A closed list, in `contract.json`.

A capability enters there by a reviewed change, as a minor. No widget ships one. An op also declares the KIND of send it
is, the name his standing rules («never», «always») hang on: it is the connector's, never the widget's. An
empty kind changes his own account and reaches nobody: it is never asked for being a `send`.
"""
from __future__ import annotations

from widgets._host.schema import DATA

#: family → its reads (op → typed input), its sets of rows, its events and its sends
CONNECTORS = DATA["connectors"]
#: part → what it is. It is drawn by the host's own page, above the widget, never inside the frame.
PARTS = DATA["parts"]
#: what the kit draws inside the frame, `import { row } from "kit"`. Each is `name(props, ...children)` and gives an element.
KIT = {name: (piece["props"], piece["draws"]) for name, piece in DATA["kit"].items()}
#: what `render(root, data, host)` receives as `host`; nothing else exists inside the frame
HOST = DATA["host"]
#: the colours of his theme, light or dark, as CSS variables of the frame
THEME = DATA["theme"]
#: the properties of an element and of a kit piece that a person reads
TEXT = DATA["view_text"]
