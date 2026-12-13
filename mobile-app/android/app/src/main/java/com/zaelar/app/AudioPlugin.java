package com.zaelar.app;

import android.content.Context;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import java.util.ArrayDeque;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * The voice's audio as the phone sees it ({@code window.ZaelarNative.audio}, through {@code www/in-app.js}) — the
 * Android twin of {@code AudioPlugin.swift}: where the sound goes, forcing the loudspeaker, and the events that stop the
 * conversation from outside (a call ringing or answered).
 *
 * It does NOT set a level: the WebView honours the page's own element volume (engine {@code services/volume.js}), and
 * {@link AudioManager}'s stream volumes are the person's system volume. Chromium puts the audio in communication mode
 * for the WebRTC call itself; this plugin reads that state and only picks the communication device when asked.
 * A call is seen through the audio mode (ringtone / in call), which needs no phone-state permission.
 *
 * Every route change, call and foreground/background move is also KEPT, numbered ({@code nseq}) and timed ({@code at},
 * ms), in a ring of {@link #TRAIL_MAX}: a paused WebView hears no event, and the page reads what it missed once it is
 * shown again ({@code trail {since}}). A device is said by its TYPE ({@code bt_a2dp}, {@code wired}…), never its name.
 */
@CapacitorPlugin(name = "ZaelarAudio")
public class AudioPlugin extends Plugin {

    static final int TRAIL_MAX = 200;
    private AudioManager am;
    private final ArrayDeque<JSObject> kept = new ArrayDeque<>();
    private int nseq = 0;
    private String lastOut = "none";
    private boolean speakerForced = false;
    private boolean inCall = false;
    private final Handler main = new Handler(Looper.getMainLooper());

    private final AudioDeviceCallback devices = new AudioDeviceCallback() {
        @Override public void onAudioDevicesAdded(AudioDeviceInfo[] added) { tellRoute("device_added"); }
        @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] removed) { tellRoute("device_removed"); }
    };

    @Override
    public void load() {
        am = (AudioManager) getContext().getSystemService(Context.AUDIO_SERVICE);
        if (am == null) return;
        am.registerAudioDeviceCallback(devices, main);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            am.addOnModeChangedListener(getContext().getMainExecutor(), this::modeChanged);
            am.addOnCommunicationDeviceChangedListener(getContext().getMainExecutor(), d -> tellRoute("override"));
        }
    }

    /** The event numbered, timed and kept in the ring, then sent to the page (which may be paused and miss it).
     *  Synchronized with {@link #trail}: events arrive on the main looper, the page's call on the plugin's thread. */
    private synchronized void tell(String event, String step, JSObject e) {
        nseq += 1;
        e.put("nseq", nseq);
        e.put("at", System.currentTimeMillis());
        e.put("step", step);
        kept.addLast(e);
        while (kept.size() > TRAIL_MAX) kept.removeFirst();
        notifyListeners(event, e);
    }

    /** {@code {since}} → {@code {events}}: every kept event after {@code since}, oldest first. */
    @PluginMethod
    public synchronized void trail(PluginCall call) {
        int since = call.getInt("since", 0);
        JSArray events = new JSArray();
        for (JSObject e : kept) if (e.optInt("nseq", 0) > since) events.put(e);
        JSObject r = new JSObject();
        r.put("events", events);
        call.resolve(r);
    }

    @Override
    protected void handleOnPause() { super.handleOnPause(); JSObject e = new JSObject(); e.put("state", "bg"); tell("audioApp", "app", e); }

    @Override
    protected void handleOnResume() { super.handleOnResume(); JSObject e = new JSObject(); e.put("state", "fg"); tell("audioApp", "app", e); }

    @Override
    protected void handleOnDestroy() {
        if (am != null) am.unregisterAudioDeviceCallback(devices);
    }

    @PluginMethod
    public void available(PluginCall call) {
        JSObject r = new JSObject();
        r.put("available", am != null);
        r.put("level", false);
        r.put("route", true);
        r.put("speaker", true);
        r.put("interruptions", Build.VERSION.SDK_INT >= Build.VERSION_CODES.S);
        call.resolve(r);
    }

    @PluginMethod
    public void route(PluginCall call) {
        call.resolve(describe());
    }

    /** {@code {on: true}} sends the voice to the loudspeaker; {@code false} hands the choice back to the system. */
    @PluginMethod
    public void setSpeaker(PluginCall call) {
        boolean on = Boolean.TRUE.equals(call.getBoolean("on", true));
        if (am == null) { call.reject("no audio service", "speaker_refused"); return; }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            if (on) {
                AudioDeviceInfo speaker = null;
                for (AudioDeviceInfo d : am.getAvailableCommunicationDevices()) {
                    if (d.getType() == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) { speaker = d; break; }
                }
                if (speaker == null || !am.setCommunicationDevice(speaker)) {
                    call.reject("speaker override refused", "speaker_refused"); return;
                }
            } else {
                am.clearCommunicationDevice();
            }
        } else {
            am.setSpeakerphoneOn(on);
        }
        speakerForced = on;
        call.resolve(describe());
    }

    private void modeChanged(int mode) {
        boolean call = mode == AudioManager.MODE_RINGTONE || mode == AudioManager.MODE_IN_CALL
                || (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU && mode == AudioManager.MODE_CALL_SCREENING);
        if (call == inCall) return;
        inCall = call;
        JSObject e = new JSObject();
        e.put("phase", call ? "began" : "ended");
        if (call) e.put("cause", "call"); else e.put("shouldResume", true);
        tell("audioInterruption", "cut", e);
    }

    private void tellRoute(String reason) {
        JSObject r = describe();
        r.put("reason", reason);
        r.put("prev_out", lastOut);
        lastOut = r.getString("out", "none");
        tell("audioRoute", "route", r);
    }

    /** The current output as one word the page can act on ({@code output}) and as its type ({@code out}) — never
     *  what the device is called (a product name is often its owner's). */
    private JSObject describe() {
        JSObject r = new JSObject();
        AudioDeviceInfo out = null;
        if (am != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) out = am.getCommunicationDevice();
        if (out == null && am != null) out = loudestOutput();
        r.put("output", out == null ? "none" : kind(out.getType()));
        r.put("out", out == null ? "none" : portKind(out.getType()));
        r.put("speakerForced", speakerForced);
        r.put("mode", am == null ? -1 : am.getMode());
        return r;
    }

    /** Without a communication device (before Android 12): a headset beats the speaker, as the system routes it. */
    private AudioDeviceInfo loudestOutput() {
        AudioDeviceInfo best = null;
        int rank = -1;
        for (AudioDeviceInfo d : am.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
            String k = kind(d.getType());
            int r = k.equals("bluetooth") ? 4 : k.equals("headphones") || k.equals("usb") ? 3
                    : k.equals("speaker") && am.isSpeakerphoneOn() ? 5 : k.equals("earpiece") ? 2 : k.equals("speaker") ? 1 : 0;
            if (r > rank) { rank = r; best = d; }
        }
        return best;
    }

    /** A device by its type, the trace's word: what kind of device, never which one. */
    static String portKind(int type) {
        switch (type) {
            case AudioDeviceInfo.TYPE_BUILTIN_SPEAKER: return "speaker";
            case AudioDeviceInfo.TYPE_BUILTIN_EARPIECE: return "receiver";
            case AudioDeviceInfo.TYPE_BLUETOOTH_A2DP: return "bt_a2dp";
            case AudioDeviceInfo.TYPE_BLUETOOTH_SCO: return "bt_hfp";
            case AudioDeviceInfo.TYPE_BLE_HEADSET:
            case AudioDeviceInfo.TYPE_BLE_SPEAKER: return "bt_le";
            case AudioDeviceInfo.TYPE_WIRED_HEADPHONES:
            case AudioDeviceInfo.TYPE_WIRED_HEADSET: return "wired";
            case AudioDeviceInfo.TYPE_USB_DEVICE:
            case AudioDeviceInfo.TYPE_USB_HEADSET: return "usb";
            default: return "other";
        }
    }

    static String kind(int type) {
        switch (type) {
            case AudioDeviceInfo.TYPE_BUILTIN_SPEAKER: return "speaker";
            case AudioDeviceInfo.TYPE_BUILTIN_EARPIECE: return "earpiece";
            case AudioDeviceInfo.TYPE_BLUETOOTH_A2DP:
            case AudioDeviceInfo.TYPE_BLUETOOTH_SCO:
            case AudioDeviceInfo.TYPE_BLE_HEADSET:
            case AudioDeviceInfo.TYPE_BLE_SPEAKER: return "bluetooth";
            case AudioDeviceInfo.TYPE_WIRED_HEADPHONES:
            case AudioDeviceInfo.TYPE_WIRED_HEADSET: return "headphones";
            case AudioDeviceInfo.TYPE_USB_DEVICE:
            case AudioDeviceInfo.TYPE_USB_HEADSET: return "usb";
            default: return "other";
        }
    }
}
