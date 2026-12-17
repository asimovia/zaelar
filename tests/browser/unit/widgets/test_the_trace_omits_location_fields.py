"""Location scalars deserve the same protection as nested device fixes."""

from widgets.payload_digest import _payload_digest


def test_a_trace_keeps_the_mode_without_the_endpoints():
    for field in ("destination", "Address", "origin", "lat", "lon", "latitude", "longitude"):
        assert _payload_digest({field: "private", "mode": "drive"}) == {"mode": "drive"}
