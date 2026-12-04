"""widgets/check/budgets.py — what a widget made for a user may cost, as `check` measures it.

They bind a folder that is not engine source: a shipped widget is reviewed by hand and carries what it needs.
"""
CODE_BYTES = 1_000_000        # the whole folder
CODE_FILES = 40
VIEW_MS_OFFLINE = 300         # `view_data()` with the network closed: it shows what it already has
VIEW_BYTES = 256_000          # one answer of `view_data()`, as JSON
CALL_SECONDS = 8              # one `view_data()` or one action, the network included
CHILD_SECONDS = 60            # the whole data level of one widget
CHILD_MEMORY_BYTES = 1 << 30
