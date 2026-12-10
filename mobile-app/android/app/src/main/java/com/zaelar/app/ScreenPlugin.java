package com.zaelar.app;

import android.view.WindowManager;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * The screen stays on while the agent is on (INI-090 S6.3): {@code keepAwake({on})} sets or clears the window's
 * keep-screen-on flag. Called by the shell's one holder ({@code frontend/app/services/screen-awake.js}) through
 * {@code window.ZaelarNative.screen} ({@code www/in-app.js}). The person can still lock the screen by hand.
 */
@CapacitorPlugin(name = "ZaelarScreen")
public class ScreenPlugin extends Plugin {

    @PluginMethod
    public void keepAwake(PluginCall call) {
        boolean on = Boolean.TRUE.equals(call.getBoolean("on", false));
        getActivity().runOnUiThread(() -> {
            if (on) getActivity().getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getActivity().getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            JSObject out = new JSObject();
            out.put("on", on);
            call.resolve(out);
        });
    }
}
