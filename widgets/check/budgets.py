"""widgets/check/budgets.py — what a widget made for a user may cost, as `check` measures it.

They bind a folder that is not engine source: a shipped widget is reviewed by hand and carries what it needs.
"""
CODE_BYTES = 1_000_000        # the whole folder
CODE_FILES = 40
VIEW_MS_OFFLINE = 300         # `view_data()` with the network closed: it shows what it already has
VIEW_BYTES = 256_000          # one answer of `view_data()`, as JSON
CALL_SECONDS = 8              # one `view_data()` or one action, the network included
CHILD_SECONDS = 60            # the whole data level of one widget
CRITERION_SECONDS = 20        # one acceptance criterion, its live sources included: past it, that one is unchecked
ACCEPT_SECONDS = 120          # every criterion of a draft together: past it, the ones not reached are unchecked
CHILD_MEMORY_BYTES = 1 << 30
SLICE_CRITERIA = 6            # the criteria of one slice of a build (INI-083 D6): a slice is small enough to finish
HOST_MEMORY_BYTES = 1 << 29     # the widget host: every widget made for the user, together

# while it RUNS — applied at the engine's own doors (`widgets/budget.py`)
STATE_BYTES = 5_000_000       # its state file, at `store.save`
DATA_BYTES = 200_000_000      # its whole data container, at an upload
TICK_MIN_S = 60               # the shortest background period
TICK_SECONDS = 10             # one `tick`
CALLS_PER_HOUR = 60           # to one provider, at `outcome.call`
FETCH_BYTES = 8_000_000       # one answer of `access.fetch` (INI-083 D3): a peak of ~24-32 MB in the process per fetch
