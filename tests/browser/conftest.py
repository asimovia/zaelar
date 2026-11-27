"""The screen tests' browser has no on-device speech service: every context it opens is told so (V2-950, v3.202 gate).

The wake ear asks Chrome whether its recogniser runs on the device (`SpeechRecognition.available`, «on the device
first», the operator's rule). In the headless Chromium these tests drive there is no such service, and that call
froze the page's whole event loop — its timers included — so a screen test that put the veil to sleep waited for
ever (`arranque/test_one_veil_one_face_one_press.py`, bisected to the commit that added the probe). The product keeps
asking; this harness removes the method in every context Playwright opens here, sync or async, so the ear behaves as
on a browser without the local mode — the provider's ear — which is the environment these tests really are.
"""
from __future__ import annotations

NO_ON_DEVICE_SPEECH = """(() => { for (const n of ["SpeechRecognition", "webkitSpeechRecognition"]) {
  const SR = window[n]; if (SR && "available" in SR) { try { delete SR.available; } catch (_) {}
  if ("available" in SR) Object.defineProperty(SR, "available", { value: undefined, configurable: true }); } } })();"""


def _patch() -> None:
    try:
        from playwright._impl import _browser, _browser_type
    except ImportError:          # no Playwright: the tests that need it skip themselves
        return
    if getattr(_browser.Browser.new_context, "_no_on_device_speech", False):
        return
    orig_new, orig_persistent = _browser.Browser.new_context, _browser_type.BrowserType.launch_persistent_context

    async def new_context(self, *a, **k):
        ctx = await orig_new(self, *a, **k)
        await ctx.add_init_script(script=NO_ON_DEVICE_SPEECH)
        return ctx

    async def launch_persistent_context(self, *a, **k):
        ctx = await orig_persistent(self, *a, **k)
        await ctx.add_init_script(script=NO_ON_DEVICE_SPEECH)
        return ctx
    new_context._no_on_device_speech = True
    _browser.Browser.new_context = new_context
    _browser_type.BrowserType.launch_persistent_context = launch_persistent_context


_patch()
