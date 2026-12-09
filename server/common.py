"""Base paths + environment loading, shared by the zaelar server routers."""
import os
import sys

from dotenv import load_dotenv

ZAELAR_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../zaelar
# Logging lives in the engine's own `logs/` folder (gitignored); `nucleo.workspace.logs_dir()` is the one resolver.
from nucleo import workspace as _workspace  # noqa: E402  (sys.path is set just below for scripts run from elsewhere)

LOG_DIR = str(_workspace.logs_dir())
os.makedirs(LOG_DIR, exist_ok=True)

if ZAELAR_DIR not in sys.path:
    sys.path.insert(0, ZAELAR_DIR)
# zaelar is self-contained: its own .env (seeded from the interview prototype's keys).
load_dotenv(os.path.join(ZAELAR_DIR, ".env"), override=True)
# DURABLE credential store (operator convention 2026-07-08): core secrets live in
# credentials/zaelar.env (gitignored, chmod 600) so they are never lost — they are loaded from there.
# Loaded AFTER .env with override=True → the store WINS over .env (same criterion as config/connectors).
# The path is the WRITER's (`config.credentials.STORE`), never a second copy of it: with `ZAELAR_WORKSPACE` set
# the writer stores under `<workspace>/credentials/`, and a reader pinned to another folder
# lost every key the wizard wrote at the next start — and, in the test suite (which always sets a temporary
# workspace), copied the developer's real keys into every test that imported the server.
from config.credentials import STORE as _CREDENTIAL_STORE  # noqa: E402

load_dotenv(_CREDENTIAL_STORE, override=True)
