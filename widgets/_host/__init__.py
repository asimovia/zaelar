"""The widget host (V2-981): the platform code that loads and runs widgets written over the one contract.

This package holds the contract as the machine enforces it. Nothing here imports the engine:

    schema    every key, type, effect, verb and limit of `widget.json`, as data
    ctx       the doors a handler receives, as signatures
    subset    the Python a widget may be written in
    catalog   the connectors and host parts a widget may name
    check     `python -m widgets._host.check <folder>`: the one gate, ours and a creator's
    page      `python -m widgets._host.page`: writes `widgets/CONTRACT.md` from the modules above
    template  a small widget that passes the gate
"""
