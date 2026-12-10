import Capacitor
import UIKit

/// The screen stays on while the agent is on (INI-090 S6.3): `keepAwake({on})` turns the system's idle timer off or
/// back on. Called by the shell's one holder (`frontend/app/services/screen-awake.js`) through
/// `window.ZaelarNative.screen` (`www/in-app.js`). He can still lock the screen by hand; nothing here prevents it.
@objc(ScreenPlugin)
public class ScreenPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "ScreenPlugin"
    public let jsName = "ZaelarScreen"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "keepAwake", returnType: CAPPluginReturnPromise),
    ]

    @objc func keepAwake(_ call: CAPPluginCall) {
        let on = call.getBool("on") ?? false
        DispatchQueue.main.async {
            UIApplication.shared.isIdleTimerDisabled = on
            call.resolve(["on": on])
        }
    }
}
