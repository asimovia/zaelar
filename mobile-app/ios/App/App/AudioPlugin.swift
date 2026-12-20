import AVFoundation
import Capacitor
import Speech
import UIKit

/// The voice's audio as the phone sees it (`window.ZaelarNative.audio`, through `www/in-app.js`): where the sound goes,
/// forcing the loudspeaker, and the events that stop the conversation from outside — a call, Siri, another app.
///
/// The page requests playback or voice on microphone transitions. WebKit and the system negotiate the route.
/// Volume stays with the device. Route notifications never write back into the session.
///
/// Every route change, interruption and foreground/background move is also KEPT, numbered (`nseq`) and timed (`at`, ms),
/// in a ring of `TRAIL_MAX`: a suspended WebView hears no event, and the page reads what it missed once it is shown
/// again (`trail {since}`). A port is said by its TYPE (`bt_a2dp`, `car`, `wired`…), never by what the device is called.
@objc(AudioPlugin)
public class AudioPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "AudioPlugin"
    public let jsName = "ZaelarAudio"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "available", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "setCapture", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "route", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "setSpeaker", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "listen", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "stopListening", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "trail", returnType: CAPPluginReturnPromise),
    ]

    static let TRAIL_MAX = 200
    private var speakerForced = false
    private let ear = WakeEar()
    private var kept: [[String: Any]] = []
    private let keptLock = NSLock()   // audio notifications arrive on their own thread, the page's call on the plugin's
    private var nseq = 0
    private var lastOut = "none"

    override public func load() {
        let center = NotificationCenter.default
        let session = AVAudioSession.sharedInstance()
        center.addObserver(self, selector: #selector(routeChanged(_:)),
                           name: AVAudioSession.routeChangeNotification, object: session)
        center.addObserver(self, selector: #selector(interrupted(_:)),
                           name: AVAudioSession.interruptionNotification, object: session)
        center.addObserver(self, selector: #selector(servicesReset(_:)),
                           name: AVAudioSession.mediaServicesWereResetNotification, object: session)
        center.addObserver(self, selector: #selector(wentBack(_:)), name: UIApplication.didEnterBackgroundNotification, object: nil)
        center.addObserver(self, selector: #selector(cameFront(_:)), name: UIApplication.willEnterForegroundNotification, object: nil)
        lastOut = Self.describe(session, forced: false)["out"] as? String ?? "none"
    }

    /// The event numbered, timed and kept in the ring, then sent to the page (which may be frozen and miss it).
    private func tell(_ event: String, _ step: String, _ data: [String: Any]) {
        keptLock.lock()
        nseq += 1
        var d = data
        d["nseq"] = nseq; d["at"] = Date().timeIntervalSince1970 * 1000; d["step"] = step
        kept.append(d)
        if kept.count > Self.TRAIL_MAX { kept.removeFirst(kept.count - Self.TRAIL_MAX) }
        keptLock.unlock()
        notifyListeners(event, data: d)
    }

    /// `{since}` → `{events}`: every kept event after `since`, oldest first.
    @objc func trail(_ call: CAPPluginCall) {
        let since = call.getInt("since") ?? 0
        keptLock.lock()
        let events = kept.filter { ($0["nseq"] as? Int ?? 0) > since }
        keptLock.unlock()
        call.resolve(["events": events])
    }

    @objc private func wentBack(_ note: Notification) { tell("audioApp", "app", ["state": "bg"]) }
    @objc private func cameFront(_ note: Notification) { tell("audioApp", "app", ["state": "fg"]) }

    deinit { NotificationCenter.default.removeObserver(self) }

    @objc func available(_ call: CAPPluginCall) {
        call.resolve(["available": true, "level": false, "route": true, "speaker": true, "interruptions": true])
    }

    /// Only a page capture transition requests a category. Route and foreground notifications are observations.
    @objc func setCapture(_ call: CAPPluginCall) {
        let open = call.getBool("open") ?? false
        DispatchQueue.main.async {
            let session = AVAudioSession.sharedInstance()
            do {
                if open {
                    var options: AVAudioSession.CategoryOptions = [.defaultToSpeaker, .allowBluetooth, .allowBluetoothA2DP]
                    if #available(iOS 26.0, *), Self.hqRequested { options.insert(.bluetoothHighQualityRecording) }
                    try session.setCategory(.playAndRecord, mode: .default, options: options)
                    try session.setActive(true)
                } else {
                    try session.setCategory(.playback, mode: .default, options: [.mixWithOthers])
                    self.speakerForced = false
                }
                call.resolve(["applied": true])
            } catch {
                call.resolve(["applied": false])
            }
        }
    }

    @objc func route(_ call: CAPPluginCall) {
        call.resolve(Self.describe(AVAudioSession.sharedInstance(), forced: speakerForced))
    }

    /// `{on: true}` sends the voice to the loudspeaker even with the earpiece as the session's default; `false` hands
    /// the choice back (a connected headset or AirPods win again). Only meaningful while the session plays and records.
    /// The override exists only to avoid the earpiece: with an external output connected (Bluetooth, wired, car) an
    /// `on` is refused, never applied. Every ask is reported as an `audioRoute` event (`reason: speaker_asked`) with
    /// who asked (`by`, the caller's own tag) and whether it was applied.
    @objc func setSpeaker(_ call: CAPPluginCall) {
        let on = call.getBool("on") ?? true
        let by = call.getString("by") ?? "unknown"
        let session = AVAudioSession.sharedInstance()
        let external = Self.externalOutput(session)
        var applied = false
        if !(on && external) {
            do {
                try session.overrideOutputAudioPort(on ? .speaker : .none)
                speakerForced = on
                applied = true
            } catch {
                NSLog("[zaelar] speaker override refused: \(error)")
            }
        }
        var data = Self.describe(session, forced: speakerForced)
        data["reason"] = "speaker_asked"
        data["asked"] = on
        data["by"] = by
        data["applied"] = applied
        if on && external { data["refusedBecause"] = "external_output" }
        data["prev_out"] = lastOut; lastOut = data["out"] as? String ?? "none"
        tell("audioRoute", "route", data)
        call.resolve(data)
    }

    /// An output that must win over the loudspeaker: one on the current route, or a Bluetooth/wired/car device the
    /// session lists as an input (a speaker override hides an A2DP-only device from the route, never a hands-free one).
    static func externalOutput(_ session: AVAudioSession) -> Bool {
        let ext: Set<AVAudioSession.Port> = [.bluetoothA2DP, .bluetoothHFP, .bluetoothLE, .headphones, .headsetMic,
                                            .carAudio, .usbAudio, .airPlay, .HDMI, .lineOut]
        if session.currentRoute.outputs.contains(where: { ext.contains($0.portType) }) { return true }
        return (session.availableInputs ?? []).contains(where: { ext.contains($0.portType) })
    }

    /// Optional on-device recognition. Playback never starts this capture.
    @objc func listen(_ call: CAPPluginCall) {
        ear.onText = { [weak self] text, final in self?.notifyListeners("heard", data: ["text": text, "final": final]) }
        ear.onStop = { [weak self] why in self?.notifyListeners("earStopped", data: ["why": why]) }
        ear.start(lang: call.getString("lang") ?? "en-US") { ok, why in call.resolve(["ok": ok, "why": why]) }
    }

    @objc func stopListening(_ call: CAPPluginCall) {
        ear.stop("asked")
        call.resolve(["ok": true])
    }

    @objc private func routeChanged(_ note: Notification) {
        let raw = (note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt) ?? 0
        let reason = AVAudioSession.RouteChangeReason(rawValue: raw)
        if reason == .newDeviceAvailable || reason == .oldDeviceUnavailable { ear.stop("route") }
        var data = Self.describe(AVAudioSession.sharedInstance(), forced: speakerForced)
        data["reason"] = Self.reasonName(reason)
        data["prev_out"] = lastOut; lastOut = data["out"] as? String ?? "none"
        NSLog("[zaelar] route %@ hqRequested=%d out=%@ in=%@ rate=%.0f hq=%@", Self.reasonName(reason), Self.hqRequested ? 1 : 0, data["outputPort"] as? String ?? "",
              data["inputPort"] as? String ?? "", AVAudioSession.sharedInstance().sampleRate,
              (data["hq"] as? [String] ?? []).joined(separator: ";"))
        tell("audioRoute", "route", data)
    }

    @objc private func interrupted(_ note: Notification) {
        guard let info = note.userInfo, let raw = info[AVAudioSessionInterruptionTypeKey] as? UInt,
              let type = AVAudioSession.InterruptionType(rawValue: raw) else { return }
        if type == .began { ear.stop("interrupted") }
        var data: [String: Any] = ["phase": type == .began ? "began" : "ended"]
        if type == .ended, let o = info[AVAudioSessionInterruptionOptionKey] as? UInt {
            data["shouldResume"] = AVAudioSession.InterruptionOptions(rawValue: o).contains(.shouldResume)
        }
        if type == .began { data["cause"] = Self.causeOf(info) }
        tell("audioInterruption", "cut", data)
    }

    /// What iOS says took the audio. A call, Siri and another app all arrive as `default` — iOS does not tell them
    /// apart without CallKit, which this app does not link — so they stay `unknown`; the page's own rows (the capture
    /// muted, the app sent back) and their timing tell the rest.
    static func causeOf(_ info: [AnyHashable: Any]) -> String {
        guard let r = info[AVAudioSessionInterruptionReasonKey] as? UInt,
              let reason = AVAudioSession.InterruptionReason(rawValue: r) else { return "unknown" }
        if reason == .builtInMicMuted { return "mic_muted" }
        if reason == .appWasSuspended { return "lock" }
        if #available(iOS 17.0, *), reason == .routeDisconnected { return "route_lost" }
        return "unknown"
    }

    @objc private func servicesReset(_ note: Notification) {
        speakerForced = false
        tell("audioInterruption", "cut", ["phase": "reset", "cause": "services_reset"])
    }

    /// The current output as one word the page can act on (`output`), and each end of the route as its port TYPE
    /// (`out`/`in`: `bt_a2dp` vs `bt_hfp`, `car`, `wired`…) — never what the device is called («<person>'s AirPods»).
    /// `outputPort`/`inputPort` are iOS's own port types (`BluetoothA2DPOutput`, `BluetoothHFP`, `Speaker`,
    /// `MicrophoneBuiltIn`…): `output` folds every Bluetooth profile into one word, and only the port type tells a
    /// stereo A2DP route from a hands-free one. `sampleRate`, `outputChannels`, `mode` and `options` complete the reading.
    static func describe(_ session: AVAudioSession, forced: Bool) -> [String: Any] {
        let out = session.currentRoute.outputs.first
        let inp = session.currentRoute.inputs.first
        return ["output": out.map { outputKind($0.portType) } ?? "none",
                "input": inp.map { outputKind($0.portType) } ?? "none",
                "out": out.map { portKind($0.portType) } ?? "none", "in": inp.map { portKind($0.portType) } ?? "none",
                "outputPort": out?.portType.rawValue ?? "none", "inputPort": inp?.portType.rawValue ?? "none",
                "sampleRate": session.sampleRate,
                "outputChannels": session.outputNumberOfChannels, "mode": session.mode.rawValue,
                "options": session.categoryOptions.rawValue,
                "outputs": session.currentRoute.outputs.map { $0.portType.rawValue },
                "availableInputs": (session.availableInputs ?? []).map { $0.portType.rawValue },
                "speakerForced": forced, "category": session.category.rawValue,
                "hqRequested": hqRequested, "hq": hqOf(session.currentRoute.inputs + (session.availableInputs ?? []))]
    }

    /// The test switch for Bluetooth high-quality recording: a launch argument (`-ZaelarBTHQ YES`), off by default.
    static var hqRequested: Bool { UserDefaults.standard.bool(forKey: "ZaelarBTHQ") }

    /// iOS 26: per Bluetooth mic port, whether it supports high-quality recording and whether it is on now
    /// («BluetoothHFP:supported,enabled» — the port's type, never its name). Empty where the OS or the port lacks it (V2-956 T5).
    static func hqOf(_ ports: [AVAudioSessionPortDescription]) -> [String] {
        guard #available(iOS 26.0, *) else { return [] }
        return ports.compactMap { p in
            guard let hq = p.bluetoothMicrophoneExtension?.highQualityRecording else { return nil }
            return "\(p.portType.rawValue):\(hq.isSupported ? "supported" : "unsupported"),\(hq.isEnabled ? "enabled" : "off")"
        }
    }

    static func outputKind(_ p: AVAudioSession.Port) -> String {
        switch p {
        case .builtInSpeaker: return "speaker"
        case .builtInReceiver: return "earpiece"
        case .builtInMic: return "mic"
        case .bluetoothA2DP, .bluetoothHFP, .bluetoothLE: return "bluetooth"
        case .headphones, .headsetMic: return "headphones"
        case .airPlay: return "airplay"
        case .carAudio: return "car"
        case .usbAudio: return "usb"
        default: return "other"
        }
    }

    /// A port by its type, the trace's word: what kind of device, never which one.
    static func portKind(_ p: AVAudioSession.Port) -> String {
        switch p {
        case .builtInSpeaker: return "speaker"
        case .builtInReceiver: return "receiver"
        case .builtInMic: return "mic"
        case .bluetoothA2DP: return "bt_a2dp"
        case .bluetoothHFP: return "bt_hfp"
        case .bluetoothLE: return "bt_le"
        case .headphones, .headsetMic, .lineIn, .lineOut: return "wired"
        case .carAudio: return "car"
        case .usbAudio: return "usb"
        case .airPlay: return "airplay"
        case .HDMI: return "hdmi"
        default: return "other"
        }
    }

    static func reasonName(_ r: AVAudioSession.RouteChangeReason?) -> String {
        switch r {
        case .newDeviceAvailable: return "device_added"
        case .oldDeviceUnavailable: return "device_removed"
        case .categoryChange: return "category"
        case .override: return "override"
        case .wakeFromSleep: return "wake"
        case .noSuitableRouteForCategory: return "no_route"
        case .routeConfigurationChange: return "configuration"
        default: return "other"
        }
    }
}

/// The app's own ear for the wake word while the page's voice is closed: the built-in mic through AVAudioEngine with no
/// voice processing (so the Bluetooth output keeps A2DP and nothing ducks) into Apple's recognizer ON the phone. It
/// only says text; the page matches the name. One recognition task lives under a minute, so it is renewed every
/// `RENEW_S`; a task that fails is renewed too, at most `MAX_FAILS` times in a row — a recognizer that keeps failing
/// (the on-device model missing, the mic taken) stops instead of looping, and the page keeps its tap.
final class WakeEar {
    static let RENEW_S = 50.0
    static let MAX_FAILS = 3
    var onText: ((String, Bool) -> Void)?
    var onStop: ((String) -> Void)?
    private let engine = AVAudioEngine()
    private var recognizer: SFSpeechRecognizer?
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var renew: Timer?
    private var fails = 0
    private var running = false

    func start(lang: String, done: @escaping (Bool, String) -> Void) {
        if running { return done(true, "running") }
        let go = { [weak self] (status: SFSpeechRecognizerAuthorizationStatus) in
            DispatchQueue.main.async {
                guard let self = self else { return }
                guard status == .authorized else { return done(false, "permission") }
                guard let r = SFSpeechRecognizer(locale: Locale(identifier: lang)), r.supportsOnDeviceRecognition else {
                    return done(false, "no_on_device")
                }
                self.recognizer = r
                let s = AVAudioSession.sharedInstance()
                try? s.setPreferredInput((s.availableInputs ?? []).first(where: { $0.portType == .builtInMic }))
                let input = self.engine.inputNode
                input.installTap(onBus: 0, bufferSize: 1024, format: input.outputFormat(forBus: 0)) { [weak self] buf, _ in
                    self?.request?.append(buf)
                }
                do { try self.engine.start() } catch {
                    input.removeTap(onBus: 0)
                    return done(false, "mic")
                }
                self.running = true; self.fails = 0
                NSLog("[zaelar] ear listening %@", lang)
                self.newTask()
                done(true, "listening")
            }
        }
        // Asked once, at the first music with the wake word on; a refused permission is never asked again.
        let now = SFSpeechRecognizer.authorizationStatus()
        if now == .notDetermined { SFSpeechRecognizer.requestAuthorization(go) } else { go(now) }
    }

    private func newTask() {
        guard running, let r = recognizer else { return }
        task?.cancel(); request?.endAudio()
        let req = SFSpeechAudioBufferRecognitionRequest()
        req.requiresOnDeviceRecognition = true
        req.shouldReportPartialResults = true
        request = req
        task = r.recognitionTask(with: req) { [weak self] result, error in
            DispatchQueue.main.async {
                guard let self = self, self.running, req === self.request else { return }
                if let result = result {
                    self.fails = 0
                    self.onText?(result.bestTranscription.formattedString, result.isFinal)
                    if result.isFinal { self.newTask() }
                } else if error != nil {
                    self.fails += 1
                    if self.fails > WakeEar.MAX_FAILS { self.stop("recognizer") } else { self.newTask() }
                }
            }
        }
        renew?.invalidate()
        renew = Timer.scheduledTimer(withTimeInterval: WakeEar.RENEW_S, repeats: false) { [weak self] _ in self?.newTask() }
    }

    func stop(_ why: String) {
        guard running else { return }
        running = false
        renew?.invalidate(); renew = nil
        task?.cancel(); task = nil
        request?.endAudio(); request = nil
        engine.stop(); engine.inputNode.removeTap(onBus: 0)
        NSLog("[zaelar] ear stopped %@", why)
        onStop?(why)
    }
}
