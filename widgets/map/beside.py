"""His saved places beside a guided trip's line (V2-980-T6): where he is on it when he saves one, and the ones he
asked to be told of ahead of him. Matched by distance to the line and by the way he was going; not a source of
`roads.SOURCES`, so they count in no gap and T7 never avoids one."""
from __future__ import annotations

from widgets.map import roads

PLACE_M = 400                      # the route line to a place of his beside it (a service area lies 100–400 m off)
ENDS_M = 500                       # a place this near where the route starts or ends is never said: home, every trip


def on_line(route, lat, lon, near):
    """(segment, the way the route runs there, its road, metres left) of a point within `near` of the line, else None."""
    if not (hit := roads._nearest(route, lat, lon)) or hit[0] > near:
        return None
    _, k, t = hit
    a, b = route["pts"][k], route["pts"][k + 1]
    return k, round(roads._bearing(a, b)), route["refs"][route["owner"][k]], route["left"][k] - t * roads._metres(a, b)


def places(route, here, saved, ends):
    """His saved places he asked to be told of (`tell`), ahead of him within PLACE_M of the line and on his side of it
    (the way he was going when he saved one, against the route's there): never one beside the route's start, its end
    or his destination (`ends`). Not a source: they count in no gap and T7 never avoids one."""
    out = []
    for place in saved:
        pt = (place["lat"], place["lon"])
        if not place.get("tell") or any(roads._metres(pt, e) < ENDS_M for e in (route["pts"][0], route["pts"][-1], *ends)):
            continue
        if not (hit := on_line(route, *pt, PLACE_M)) or hit[3] >= here:
            continue                                         # off his route, or behind him
        way = roads._way({"way": place.get("way")}, route, hit[0])
        if way != "against":
            out.append({"id": "place:" + place["placeId"], "kind": "place", "name": place["name"], "road": "", "way": way,
                        "lat": place["lat"], "lon": place["lon"], "left": round(hit[3]), "end": round(hit[3]), "inside": False,
                        "ahead": round(here - hit[3]), "since": None, "source": "", "said": True,
                        "reach": roads.KINDS["place"]["reach"]})
    return out
