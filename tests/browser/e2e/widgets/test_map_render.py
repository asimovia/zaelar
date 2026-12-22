"""The map card, RENDERED in Chromium from the shipped widget.js (demo run, 2026-09-26): every pin lands INSIDE
the view (the fit is real), the pins are numbered in order, the list says the same, the selected one is marked,
a pin click goes through ctx.action("select"), the tiles are requested for the fitted zoom, and a hostile place
name is text."""
import asyncio
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[4]
WJS = (ROOT / "widgets/map/widget.js").read_text(encoding="utf-8")
DATA = {"title": "This weekend", "selected": 2, "places": [
    {"id": "pin-one", "name": "Griffith Observatory", "address": "Los Angeles", "lat": 34.118, "lon": -118.300},
    {"name": "Crypto.com Arena <img src=x>", "address": "Los Angeles", "lat": 34.043, "lon": -118.267},
    {"name": "Runyon Canyon", "address": "Los Angeles", "lat": 34.112, "lon": -118.350}]}

_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#1F242B}
#card{width:640px;height:520px}</style></head><body><div id="card"></div>
<script type="module">
  import { render } from "/w.js";
  window.__acts = [];
  render(document.getElementById("card"), __DATA__, { action: (a, p) => window.__acts.push([a, p]), lang: "en" });
  window.__ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def playwright_available():
    try:
        import playwright.async_api  # noqa: F401
    except Exception:  # pragma: no cover
        pytest.skip("playwright not installed")
    return True


def test_the_pins_fit_the_view_and_select_through_the_voice_door(playwright_available):
    async def go():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            b = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
            pg = await b.new_page(viewport={"width": 900, "height": 700})
            tiles, errors = [], []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            async def tile(route):
                tiles.append(route.request.url)
                await route.fulfill(status=200, content_type="image/png", body=b"")

            await pg.route("https://tile.openstreetmap.org/**", tile)
            await pg.route("http://map.test/", lambda r: r.fulfill(
                status=200, content_type="text/html", body=_HTML.replace("__DATA__", json.dumps(DATA))))
            await pg.route("http://map.test/w.js", lambda r: r.fulfill(
                status=200, content_type="text/javascript", body=WJS))
            for module in (ROOT / "widgets/map/js").glob("*.js"):
                await pg.route("http://map.test/js/" + module.name, lambda r: r.fulfill(
                    status=200, content_type="text/javascript", path=ROOT / "widgets/map/js" / r.request.url.split("/")[-1]))
            await pg.goto("http://map.test/")
            await pg.wait_for_function("() => window.__ready === true")
            await pg.wait_for_timeout(300)
            m = await pg.evaluate("""() => {
              const v = document.querySelector('.mapview').getBoundingClientRect();
              const pins = [...document.querySelectorAll('.mappin')];
              return {
                inside: pins.every(p => { const r = p.getBoundingClientRect();
                  const x = r.left + r.width / 2, y = r.bottom;
                  return x > v.left && x < v.right && y > v.top && y < v.bottom; }),
                nums: pins.map(p => p.querySelector('b').textContent),
                on: pins.filter(p => p.classList.contains('is-on')).map(p => p.querySelector('b').textContent),
                rows: [...document.querySelectorAll('.maprow span')].map(s => s.textContent),
                injected: !!document.querySelector('.maprow img, .mappin img'),
                tiles: document.querySelectorAll('.maptile').length,
              };
            }""")
            await pg.click('.mappin:nth-of-type(1)',timeout=2000)
            m["acts"] = await pg.evaluate("() => window.__acts")
            m["tile_urls"], m["errors"] = tiles, errors
            await b.close()
            return m
    m = asyncio.run(go())
    assert not m["errors"], m["errors"]
    assert m["inside"], "every pin must land inside the fitted view"
    assert m["nums"] == ["1", "2", "3"] and m["on"] == ["2"], m
    assert m["rows"][0] == "Griffith Observatory" and "<img" in m["rows"][1] and not m["injected"]
    assert m["tiles"] >= 4 and m["tile_urls"], "the fitted view is covered by tiles"
    z = {int(u.split("tile.openstreetmap.org/")[1].split("/")[0]) for u in m["tile_urls"]}
    assert len(z) == 1 and 11 <= z.pop() <= 15, "three places across LA fit at city zoom"
    assert m["acts"] and m["acts"][0][0] == "select"


def test_the_tiles_come_from_a_provider_that_needs_no_key():
    """Demo pass 2026-09-28 (full14 W1): every CARTO basemap tile came back as an «API KEY REQUIRED» image."""
    assert "cartocdn" not in WJS and "tile.openstreetmap.org" in WJS


@pytest.mark.parametrize("width,height", [(320,640), (640,320), (1180,720)])
def test_navigation_fits_between_the_maneuver_and_the_trip_summary(width, height, playwright_available):
    """A synthetic GPS route. Only an explicit local preview asks the tile provider for its public base map."""
    import os
    from playwright.sync_api import sync_playwright
    screenshots = os.environ.get("MAP_SHOTS")
    lang = json.loads((ROOT / "i18n/genesis/es/ui.json").read_text())
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width":width,"height":height}, locale="es-ES")
        if not screenshots:
            page.route("https://tile.openstreetmap.org/**", lambda r: r.fulfill(
                content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>'))
        page.route("http://map.test/", lambda r:r.fulfill(content_type="text/html", body=
                   '<!doctype html><meta charset="utf-8"><style>body{margin:0}#card{height:100%}html,body{height:100%}</style><div id="card"></div>'))
        page.route("http://map.test/widget.js",lambda r:r.fulfill(content_type="text/javascript", body=WJS))
        for file in ("planner", "guidance", "styles"):
            page.route("http://map.test/js/" + file + ".js",lambda r:r.fulfill(
                content_type="text/javascript", path=ROOT / "widgets/map/js" / r.request.url.split("/")[-1]))
        page.goto("http://map.test/")
        for name in ("palette.css", "components.css"):
            page.add_style_tag(path=ROOT / "frontend/app/core" / name)
        page.evaluate("""async words => {
          const {render} = await import('/widget.js');
          const start = [2.16311,41.38823], turn = [2.16474,41.38944], end = [2.16991,41.38557];
          const ctx = {lang:'es', t:(k,p)=>Object.entries(p||{}).reduce((s,[key,v])=>s.replace('{'+key+'}',v),words[k] || k),
            screen: async () => 'mobile:preview', fullscreen: () => { window.full = (window.full || 0) + 1; },
            device: async () => ({watchLocation(cb){window.gps=cb; return () => {};}}),
            action:async () => ({ok:true,duration:185,steps:[
              {type:'depart',points:[start,turn]},
              {type:'turn',modifier:'right',name:'Passeig de Gràcia',points:[turn,end]},
              {type:'arrive',points:[end]}
            ]})};
          window.draw = data => render(document.querySelector('#card'),data,ctx);
          window.target = {name:'Plaça de Catalunya',lat:end[1],lon:end[0],trip:'preview',mode:'driving',dev:'mobile:preview',
            links:{google:'https://www.google.com/maps/',apple:'https://maps.apple.com/'}};
          window.draw({places:[], area:{lat:start[1],lon:start[0]}});
        }""", {k:v for k,v in lang.items() if k.startswith("widgets.map.")})

        def capture(stage):
            if screenshots:
                page.wait_for_timeout(1200)
                page.screenshot(path=ROOT / "tests/runs" / f"map-{width}-{stage}.png")
        capture("search")
        assert page.locator(".mapview").evaluate("(e) => e.clientHeight >= innerHeight - 2")
        page.evaluate("() => window.draw({guidance:window.target})")
        # The screen that asked guides by itself: no consent box, no start button, the map takes the screen.
        page.wait_for_function("() => !!window.gps", timeout=1500)
        capture("locating")
        assert page.locator(".mapmaneuver strong").inner_text() == lang["widgets.map.locating"]
        assert "Plaça de Catalunya" in page.locator(".mapguide").inner_text()
        assert not page.locator(".mapguide input[type=checkbox]").count()
        assert page.evaluate("() => window.full") == 1
        page.evaluate("() => window.draw({guidance:window.target, places:[]})")
        assert page.evaluate("() => window.full") == 1, "repainting the same trip keeps it, it does not start again"
        assert page.get_by_role("button", name=lang["widgets.map.stop"]).is_visible()
        assert page.locator(".mapguide").evaluate("el => el.scrollHeight <= el.clientHeight + 1")
        assert page.locator(".mapctl").evaluate("el => el.getBoundingClientRect().bottom < document.querySelector('.mapguide').getBoundingClientRect().top")
        page.evaluate("() => window.gps({lat:41.38823,lon:2.16311,accuracy:4,heading:45})")
        capture("live")
        assert page.locator(".mapmaneuver").is_visible()
        assert "Passeig" in page.locator(".mapmaneuver").inner_text()
        assert page.locator(".maparrival time").count() == 1
        assert page.evaluate("""() => {
          const rect = sel => document.querySelector(sel).getBoundingClientRect();
          const top = rect('.mapmaneuver'), bottom = rect('.maparrival'), ctl = rect('.mapctl'), pos = rect('.maptrack circle');
          return [top,bottom,ctl].every(r=>r.left>=0 && r.right<=innerWidth && r.top>=0 && r.bottom<=innerHeight)
            && top.bottom < pos.top && pos.bottom < bottom.top && ctl.bottom < bottom.top && ctl.top > top.bottom;
        }""")
        browser.close()
