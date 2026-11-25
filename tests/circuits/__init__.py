"""Circuits: ONE real order per circuit, against a real engine, and its effect checked where it lives.

A circuit is a short list of steps. Each step says a line by text (`POST /api/flash/say`, the same manager the
voice uses) to a throwaway sandbox engine that runs the shipped model table, then polls the engine's own state —
a widget's data, the task rows, the messaging double, the event stream — until the declared effect is there or
the step's time is up. Nothing reads the prose of the reply as a verdict.

    ./.venv/bin/python -m tests.circuits                 # every circuit
    ./.venv/bin/python -m tests.circuits C03 C09         # these
    ./.venv/bin/python -m tests.circuits C03 --state     # from a copy of this checkout's state (`state.py`)
    ./.venv/bin/python -m tests.circuits --list

An empty engine is a new install; one started from a copied state is an install with a life behind it. They show
different failures, so a circuit is worth running on both.

What every circuit is also held to (`run.common`): no alert and no recovered turn, no consequence a step did not
declare, no task left unfinished. A circuit that is red is tried again up to `--tries` times and reported `k/n`.

The circuits are data (`circuits.json`); the runner knows no circuit by name.
"""
