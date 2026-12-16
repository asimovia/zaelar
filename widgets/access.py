"""widgets/access.py — what a widget may REACH, declared in its manifest (`uses`) and given through one door.

    "uses": ["net:api.open-meteo.com", "device.location", "contacts.read", "agenda.read", "messages.read",
             "memory.write", "connector:agenda"]

  · `net:<host>`        a host its `data.py` calls — through `of(<id>).fetch(url)`, the only network a generated
                        widget has — or its screen loads an image from;
  · `device.<sensor>`   a sensor it reads through `ctx.device()`;
  · `<data>.read`       the person's contacts, agenda or messages, read through `of(<id>).rows(...)` — the rows those
                        widgets already declare, never their files;
  · `memory.read`       what the person told the assistant, recalled by a query (`of(<id>).recall(...)`);
  · `memory.write`      notes of its own in memory, under its own slot (`background.TickCtx.remember`);
  · `connector:<family>` the connector shelf that feeds it (what `connector_families` said);
  · `engine:<module>`   an engine package a SHIPPED widget's `data.py` imports (its folder is the anchor:
                        `paths.shipped`); a generated widget imports the standard library and `widgets` only.

The `<data>.read` a widget may declare are the ones a shipped widget OFFERS (`"offers"` in its manifest): anything
else — mail, a cluster — is refused, so a build says «not possible» instead of shipping a promise. Nothing here
writes outside the widget.

What of the person's a widget reaches (`his`: their data and every `device.<sensor>`) needs their yes when it is
installed, and again when the hosts it calls grow (`asks`, read by the worker's policy); every widget is held to its
hosts at `outcome.call` (`host_allowed`). A manifest with no `uses` has network only when the widget came with the
engine, by its folder (`paths.is_repo_source`): a generated one with no list reaches no host (INI-083 N8). This door
holds only what leaves through it; what the screen (`widget.js`) sends is not held here (CRIT-K70, C3).
"""
from __future__ import annotations

import json
import os

NET, CONNECTOR, ENGINE, LEGACY = "net:", "connector:", "engine:", "connector_families"
MEMORY_READ = "memory.read"

#: Where `rows` and `recall` read from when it is not the person's data: inside `widgets/check`, the sentinel rows the
#: check hands (`widgets/check/sentinel.py`). None everywhere else.
SOURCE = None


def _is_host(h: str) -> bool:
    return bool(h) and h[0].isalnum() and h[-1].isalnum() and all(c.isalnum() or c in ".-:" for c in h) and h == h.lower()


def _named_hosts(src: str) -> set[str]:
    """Every host a source names after `http://` or `https://` — but the SVG and XHTML namespace, a name nobody loads."""
    out, parts = set(), src.split("://")
    for before, after in zip(parts, parts[1:]):
        if before.endswith(("http", "https")):
            end = next((i for i, c in enumerate(after) if not (c.isalnum() or c in ".-:")), len(after))
            out.add(after[:end].lower().rstrip(".:"))
    return out - {"", "www.w3.org"}


def _is_name(s: str) -> bool:
    return bool(s) and s.replace("_", "").replace("-", "").isalnum() and s == s.lower()


class Refused(Exception):
    """The widget asked for something its manifest does not declare."""


def _reads() -> dict[str, str]:
    """The person's data a widget may declare, and the widget whose declared rows hold it: what each shipped widget
    `offers` in its manifest (`paths.shipped`)."""
    from . import paths
    return {str(o): wid for wid, man in paths.shipped().items() for o in (man.get("offers") or []) if str(o).strip()}


def holders() -> set[str]:
    """The widgets that hold the person's data a widget may read."""
    return set(_reads().values())


def his_fields(cspec: dict) -> list[str]:
    """The fields a holder's collection declares as HIS (`"his": ["name", "phones.value"]`): the values of his
    records. Nothing else of a row (a status, a group the widget ships) is his."""
    return [str(f) for f in ((cspec or {}).get("his") or []) if isinstance(f, str) and f.strip()]


def identifying(cspec: dict) -> dict[str, str]:
    """The fields of his a collection declares as IDENTIFYING ON THEIR OWN, each with the OWNER'S KEY that says
    whether one value of it names one person or place of his (`"identifying": {"address": "identity.address_key"}`:
    a function of the holder's package, value -> key, "" for a value that names nobody, like a door number). The key
    is also the form two values compare by: the door asks it about a draft's words, so «600 11 22 33» keys as
    «+34600112233» does. An empty key name is the value's text form (`fold`). How good the key is belongs to its owner,
    never to the door."""
    raw = (cspec or {}).get("identifying") or {}
    if isinstance(raw, (list, tuple)):
        raw = {f: "" for f in raw}
    return {str(f): str(k or "") for f, k in raw.items() if isinstance(f, str) and f.strip()} if isinstance(raw, dict) else {}


def parts(cspec: dict) -> dict[str, str]:
    """The fields of his a collection declares as CARRYING another field of the same row (`"parts": {"address":
    "city"}`: an address carries its row's city). The rest of the value — the address without ITS row's city, the
    place — is a value of his of its own, which names nobody alone and makes his record with any other field (INI-083
    N13). Which field carries which is its owner's to say, never the door's."""
    raw = (cspec or {}).get("parts") or {}
    return {str(f): str(g) for f, g in raw.items() if str(f or "").strip() and str(g or "").strip()} if isinstance(
        raw, dict) else {}


def declared(man: dict | None) -> list[str]:
    """The manifest's `uses`, as written; a manifest that still says `connector_families` reads as those shelves."""
    uses = (man or {}).get("uses")
    if isinstance(uses, list):
        return [str(u).strip() for u in uses if isinstance(u, str) and u.strip()]
    return [CONNECTOR + str(f).strip() for f in ((man or {}).get(LEGACY) or []) if str(f or "").strip()]


def families(man: dict | None) -> list[str]:
    return [u[len(CONNECTOR):] for u in declared(man) if u.startswith(CONNECTOR)]


def hosts(man: dict | None) -> list[str]:
    return [u[len(NET):] for u in declared(man) if u.startswith(NET)]


def engine_modules(man: dict | None) -> set[str]:
    """The engine packages a manifest declares its `data.py` imports (`engine:<module>`)."""
    return {u[len(ENGINE):] for u in declared(man) if u.startswith(ENGINE)}


def personal(man: dict | None) -> list[str]:
    """The entries that read the person's own data."""
    return [u for u in declared(man) if u in _reads() or u == MEMORY_READ]


def his(man: dict | None) -> list[str]:
    """Everything of the person's a widget reaches (INI-083 N8): his data (`personal`) and every sensor of his device
    (`device.<sensor>`: where he is, how he moves — his by default, whichever sensor it is)."""
    return personal(man) + [u for u in declared(man) if u.startswith("device.")]


def problem(man: dict, folder: str = "") -> str | None:
    """Why this manifest's `uses` is not well formed, or None. With a `folder` that declares hosts, every host its
    screen names must be one of them."""
    uses = man.get("uses")
    if uses is None:
        return None
    if not isinstance(uses, list) or not all(isinstance(u, str) and u.strip() for u in uses):
        return "uses is a list of strings: what the widget reaches (net:<host>, device.<sensor>, contacts.read, …)"
    reads = _reads()
    for u in declared(man):
        ok = (u in reads or u in (MEMORY_READ, "memory.write") or (u.startswith("device.") and _is_name(u[7:]))
              or (u.startswith(CONNECTOR) and _is_name(u[len(CONNECTOR):]))
              or (u.startswith(ENGINE) and _is_name(u[len(ENGINE):]))
              or (u.startswith(NET) and _is_host(u[len(NET):])))
        if not ok:
            return f"uses: «{u}» is not something a widget can reach (net:<host>, device.<sensor>, {', '.join(reads)}, memory.read, memory.write, connector:<family>)"
    if folder and hosts(man):
        from . import paths
        undeclared = sorted(_named_hosts(paths.client_source(folder)) - {h.lower() for h in hosts(man)})
        if undeclared:
            return f"widget.js names a host its manifest does not declare: add net:{undeclared[0]} to uses"
    return None


def _manifest(folder: str | None) -> dict:
    path = os.path.join(folder or "", "manifest.json")
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError) as e:       # unreadable reads as a manifest that declares nothing, and it is said
        __import__("loguru").logger.warning(f"access: {path} could not be read ({type(e).__name__})")
        got = None
    return got if isinstance(got, dict) else {}


def asks(folder: str) -> dict:
    """What installing the draft in `folder` must ask the person first, or {}: what of his it would reach that the
    widget installed now does not, and the hosts it calls — asked again when a widget that reaches something of his
    calls a host his earlier yes did not name (INI-083 N8: what of his it reads may leave to those hosts). One yes
    covers the pair; nothing more is asked while it runs."""
    from . import paths
    draft, now = _manifest(folder), _manifest(paths.dir_for(os.path.basename(os.path.abspath(folder))))
    new = [u for u in his(draft) if u not in his(now)]
    named = {h.lower() for h in hosts(now)} if his(now) else set()
    grew = bool(his(draft)) and any(h.lower() not in named for h in hosts(draft))
    if not (new or grew):
        return {}
    return {"widget": os.path.basename(os.path.abspath(folder)), "reads": new or his(draft), "hosts": hosts(draft)}


def host_allowed(wid: str, provider: str) -> bool:
    """May `wid` call this provider? Only a host its manifest declares in `uses`. A manifest with no `uses` reaches
    the network only when the widget came with the engine — by its folder (`paths.is_repo_source`), never its name: a
    widget made for him with no `uses` has no network (INI-083 N8). The provider is `<anything>:<host>` or the host."""
    from . import paths
    folder = paths.dir_for(wid)
    man = _manifest(folder)
    if "uses" not in man:
        return bool(folder) and paths.is_repo_source(folder)
    allowed = {h.lower() for h in hosts(man)}
    said = str(provider or "").lower()
    return said in allowed or said.split(":", 1)[-1] in allowed


class Access:
    """What ONE widget declared, and nothing else."""

    def __init__(self, wid: str, uses: list[str]):
        self.widget_id, self.uses = wid, tuple(uses)

    def rows(self, use: str, collection: str, where: dict | None = None) -> list[dict]:
        """The rows of the person's data this widget declared (`contacts.read`, `agenda.read`, `messages.read`),
        from a collection the widget that holds them declares; `where` in the rows grammar."""
        if use not in _reads() or use not in self.uses:
            raise Refused(f"widget '{self.widget_id}' does not declare «{use}» in its manifest's uses")
        from . import rows as _rows
        holder = _reads()[use]
        if collection not in _rows.declared(holder):
            raise Refused(f"«{holder}» declares no collection «{collection}»: {', '.join(_rows.declared(holder))}")
        if SOURCE is not None:
            return SOURCE.rows(holder, collection)
        return [dict(r) for r in _rows.select(holder, collection, where)]

    def recall(self, query: str, k: int = 8) -> list[str]:
        """What the person told the assistant that answers `query` — their facts in memory, as text lines. For a
        widget that declared `memory.read`. Nothing is invented: no match is an empty list."""
        if MEMORY_READ not in self.uses:
            raise Refused(f"widget '{self.widget_id}' does not declare «{MEMORY_READ}» in its manifest's uses")
        if SOURCE is not None:
            return SOURCE.lines(str(query or ""))
        from memory import api as _memory
        got = _memory.recall(str(query or ""), k=max(1, min(int(k), 20)), where="memory", embed_budget_ms=1500.0)
        return [str(x.get("text") or "") for x in got.get("lines", []) if x.get("text")]


    def fetch(self, url: str, *, method: str = "GET", headers: dict | None = None, body: bytes | str | None = None,
              timeout: float = 6.0) -> dict:
        """The widget's ONE way to the network: `url` on a host it declared (`net:<host>`), redirects included.
        Answers {"status", "text", "headers"} plus "url" after a redirect; an HTTP error is an answer with its status, an unreachable host raises.
        An answer longer than `budgets.FETCH_BYTES` is cut there and SAYS so: `"truncated": true`, and `"size"` when the
        host declared its length — a widget never takes the first part of a feed for all of it.
        It goes through `connectors/outcome.call`, so it is reported, counted and ended like every call of a widget."""
        import urllib.error
        import urllib.parse
        import urllib.request
        from connectors import outcome
        from .check import budgets as B
        allowed = {h.lower() for h in self.uses_hosts()}

        def host_of(u: str) -> str:
            parts = urllib.parse.urlsplit(u)
            host = parts.netloc.lower()
            if parts.scheme not in ("https", "http") or host not in allowed:
                raise Refused(f"widget '{self.widget_id}' does not declare «{NET}{host or u}» in its manifest's uses")
            return host

        redirected = ""

        class _Declared(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, hdrs, newurl):
                nonlocal redirected
                host_of(newurl)
                redirected = newurl
                return super().redirect_request(req, fp, code, msg, hdrs, newurl)

        host = host_of(url)
        data = body.encode("utf-8") if isinstance(body, str) else body
        req = urllib.request.Request(url, data=data, method=str(method or "GET").upper(), headers=dict(headers or {}))

        def answer(status: int, hdrs, stream) -> dict:
            raw = stream.read(B.FETCH_BYTES + 1)
            out = {"status": status, "headers": dict(hdrs or {}), "text": raw[:B.FETCH_BYTES].decode("utf-8", "replace")}
            if redirected:
                out["url"] = redirected
            if len(raw) > B.FETCH_BYTES:
                out["truncated"] = True
                size = str(out["headers"].get("Content-Length") or out["headers"].get("content-length") or "")
                if size.isdigit():
                    out["size"] = int(size)
            return out

        def go() -> dict:
            try:
                with urllib.request.build_opener(_Declared).open(req, timeout=min(float(timeout), B.CALL_SECONDS)) as r:
                    return answer(r.status, r.headers, r)
            except urllib.error.HTTPError as e:
                return answer(e.code, e.headers, e)
        return outcome.call(f"{self.widget_id}:{host}", "fetch", go, refused=lambda got: got["status"] >= 400)

    def uses_hosts(self) -> list[str]:
        return [u[len(NET):] for u in self.uses if u.startswith(NET)]


def direct_network(source: str) -> str:
    """The module a `data.py` brings to reach the network by itself, or '': a generated widget's network is `fetch`.
    `urllib.parse` builds a URL and reaches nothing, so it stays. A process started from `os` is the same way out."""
    import ast
    tree = ast.parse(source)
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [f"{n.module}.{a.name}" if n.module == "urllib" else str(n.module or "")
              for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names]
    closed = set("urllib http socket ssl ftplib smtplib poplib imaplib telnetlib xmlrpc asyncio subprocess importlib "
                 "ctypes requests httpx aiohttp websockets".split())
    for name in names:
        if name.split(".")[0] in closed and not name.startswith("urllib.parse"):
            return name
    def starts(name: str) -> bool:
        return name in ("system", "popen", "fork", "forkpty") or name.startswith(("exec", "spawn", "posix_spawn"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ("os", "posix") and starts(n.attr):
            return f"os.{n.attr}"
        if isinstance(n, ast.ImportFrom) and n.module in ("os", "posix"):
            for a in n.names:
                if starts(a.name) or a.name == "*":
                    return f"os.{a.name}"
        if isinstance(n, ast.Import) and any(a.name == "posix" for a in n.names):
            return "posix"
    called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    return "__import__" if "__import__" in called else ""


def of(wid: str) -> Access:
    """The door for widget `wid`, from its own `data.py`. Inside a hook, only the widget that is running."""
    from . import budget, paths
    wid = str(wid or "").split("::", 1)[0]
    running = budget.running_widget()
    if running and running != wid:
        raise Refused(f"widget '{running}' asked for the access of '{wid}'")
    return Access(wid, declared(_manifest(paths.dir_for(wid))))
