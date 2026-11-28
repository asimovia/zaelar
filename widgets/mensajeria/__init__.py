# Unified messaging widget. Package marker so `widgets.mensajeria.data` imports cleanly.
# V2-955 M2a bridge: six modules moved to `widgets/messages/`; the old names ARE those modules for an engine already
# running from this checkout (it imports lazily). Removed after the next restart, before M2c.
import sys as _sys
from widgets.messages import drafts, media, names, policy, sent, thread  # noqa: E402,F401
_sys.modules.update({f"{__name__}.{_m.__name__.rsplit('.', 1)[1]}": _m for _m in (drafts, media, names, policy, sent, thread)})
