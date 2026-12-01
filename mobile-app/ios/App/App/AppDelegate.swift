import AVFoundation
import Capacitor
import UIKit

/// The app is one full-screen WKWebView (Capacitor's bridge view controller) showing the engine's `/m` shell.
/// Native code here is limited to the phone's "hands"; today that is the audio session for in-WebView voice.
@UIApplicationMain
class AppDelegate: UIResponder, UIApplicationDelegate {

    var window: UIWindow?

    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        configureAudioSession()
        return true
    }

    func applicationDidBecomeActive(_ application: UIApplication) {
        // Another app (a call, music) may have taken the session while we were away: claim it again on foreground.
        configureAudioSession()
    }

    /// Voice v1 runs inside the WebView (WebRTC). Without this the session stays `soloAmbient`: the agent's voice
    /// comes out of the earpiece at call volume once the mic opens, and Bluetooth headsets are ignored.
    ///
    /// Bluetooth OUTPUT goes over A2DP (stereo, full band), never the hands-free profile: `.allowBluetoothA2DP`
    /// without `.allowBluetooth`, mode `.default`. With `.allowBluetooth` (HFP) and `.voiceChat`, music played in the
    /// page reached a car or headphones as a mono, narrow-band phone call. The cost: the mic is the phone's own, not
    /// the headset's, and the system's voice-processing echo cancellation is not forced by the mode (the page still
    /// asks WebRTC for its own). `.videoChat` is avoided on purpose: it turns HFP back on. Measured on a device (2026-11-28):
    /// while the page holds a live voice session (capture + WebRTC), WebKit's own session turns a Bluetooth headset into
    /// a hands-free call whatever this category says; only a closed voice session gives A2DP back. The page closes its
    /// voice while media plays on a Bluetooth output for that reason; `AudioPlugin` reports the real port type.
    private func configureAudioSession() {
        let session = AVAudioSession.sharedInstance()
        do {
            var options: AVAudioSession.CategoryOptions = [.defaultToSpeaker, .allowBluetoothA2DP]
            // iOS 26: a headset that supports Bluetooth high-quality recording (AirPods with H2) records over its own
            // wideband link without the hands-free profile. Apple warns it may add input latency and is not meant for
            // real time, and this is a live voice: OFF unless a test launch asks for it (`-ZaelarBTHQ YES`), so his
            // AirPods are measured both ways in the same build. `AudioPlugin.describe` says which (V2-956 T5). It
            // reaches no store build before the numbers (latency both ways, A2DP kept or lost) are in V2-956.
            if #available(iOS 26.0, *), AudioPlugin.hqRequested { options.insert(.bluetoothHighQualityRecording) }
            try session.setCategory(.playAndRecord, mode: .default, options: options)
            NSLog("[zaelar] audio session hqRequested=%d options=%lu", AudioPlugin.hqRequested ? 1 : 0, options.rawValue)
            try session.setActive(true)
        } catch {
            NSLog("[zaelar] audio session not configured: \(error)")
        }
    }

    func application(_ app: UIApplication, open url: URL, options: [UIApplication.OpenURLOptionsKey: Any] = [:]) -> Bool {
        return ApplicationDelegateProxy.shared.application(app, open: url, options: options)
    }

    func application(_ application: UIApplication, continue userActivity: NSUserActivity, restorationHandler: @escaping ([UIUserActivityRestoring]?) -> Void) -> Bool {
        return ApplicationDelegateProxy.shared.application(application, continue: userActivity, restorationHandler: restorationHandler)
    }
}
