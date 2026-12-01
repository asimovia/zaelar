import AVFoundation
import Capacitor
import Speech

/// The voice's audio as the phone sees it (`window.ZaelarNative.audio`, through `www/in-app.js`): where the sound goes,
/// forcing the loudspeaker, and the events that stop the conversation from outside — a call, Siri, another app.
///
/// What it does NOT do, on purpose: set a level. iOS has no public way to scale what a WKWebView plays, and the system
/// volume is the person's; the agent's voice level is a Web Audio gain inside the page (engine `services/volume.js`).
/// The session's category is set once by `AppDelegate.swift` and driven by WebKit while the page captures; this plugin
/// reads it, overrides only the output port when asked, and never changes its category or activates it.
@objc(AudioPlugin)
public class AudioPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "AudioPlugin"
    public let jsName = "ZaelarAudio"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "available", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "route", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "setSpeaker", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "listen", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "stopListening", returnType: CAPPluginReturnPromise),
    ]

    private var speakerForced = false
    private let ear = WakeEar()

    override public func load() {
        let center = NotificationCenter.default
        let session = AVAudioSession.sharedInstance()
        center.addObserver(self, selector: #selector(routeChanged(_:)),
                           name: AVAudioSession.routeChangeNotification, object: session)
        center.addObserver(self, selector: #selector(interrupted(_:)),
                           name: AVAudioSession.interruptionNotification, object: session)
        center.addObserver(self, selector: #selector(servicesReset(_:)),
                           name: AVAudioSession.mediaServicesWereResetNotification, object: session)
    }

    deinit { NotificationCenter.default.removeObserver(self) }

    @objc func available(_ call: CAPPluginCall) {
        call.resolve(["available": true, "level": false, "route": true, "speaker": true, "interruptions": true])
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
        notifyListeners("audioRoute", data: data)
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

    /// `{lang}` → `{ok, why}`. While the page's voice is closed for music (the web's `media-hold.js`), an ear of the
    /// app's own hears the phone's built-in mic WITHOUT voice processing — measured 2026-11-28: the AirPods stay on
    /// A2DP 48 kHz, nothing ducks — and says what it hears as text (`heard {text, final}`); the page's own wake-word
    /// matcher decides. Recognition runs ON the phone or not at all. It stops by itself on an interruption or a device
    /// change (`earStopped {why}`), never asks twice for a refused permission, and never touches the session's category.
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
        NSLog("[zaelar] route %@ hqRequested=%d out=%@ in=%@ rate=%.0f hq=%@", Self.reasonName(reason), Self.hqRequested ? 1 : 0, data["outputPort"] as? String ?? "",
              data["inputPort"] as? String ?? "", AVAudioSession.sharedInstance().sampleRate,
              (data["hq"] as? [String] ?? []).joined(separator: ";"))
        notifyListeners("audioRoute", data: data)
    }

    @objc private func interrupted(_ note: Notification) {
        guard let info = note.userInfo, let raw = info[AVAudioSessionInterruptionTypeKey] as? UInt,
              let type = AVAudioSession.InterruptionType(rawValue: raw) else { return }
        if type == .began { ear.stop("interrupted") }
        var data: [String: Any] = ["phase": type == .began ? "began" : "ended", "t": Date().timeIntervalSince1970 * 1000]
        if type == .ended, let o = info[AVAudioSessionInterruptionOptionKey] as? UInt {
            data["shouldResume"] = AVAudioSession.InterruptionOptions(rawValue: o).contains(.shouldResume)
        }
        if type == .began, let r = info[AVAudioSessionInterruptionReasonKey] as? UInt {
            data["reason"] = r == AVAudioSession.InterruptionReason.builtInMicMuted.rawValue ? "mic_muted" : "default"
        }
        notifyListeners("audioInterruption", data: data)
    }

    @objc private func servicesReset(_ note: Notification) {
        speakerForced = false
        notifyListeners("audioInterruption", data: ["phase": "reset", "t": Date().timeIntervalSince1970 * 1000])
    }

    /// The current output as one word the page can act on, plus what iOS calls it (e.g. «AirPods Pro de Ana»).
    /// `outputPort`/`inputPort` are iOS's own port types (`BluetoothA2DPOutput`, `BluetoothHFP`, `Speaker`,
    /// `MicrophoneBuiltIn`…): `output` folds every Bluetooth profile into one word, and only the port type tells a
    /// stereo A2DP route from a hands-free one. `sampleRate`, `outputChannels`, `mode` and `options` complete the reading.
    static func describe(_ session: AVAudioSession, forced: Bool) -> [String: Any] {
        let out = session.currentRoute.outputs.first
        let inp = session.currentRoute.inputs.first
        return ["output": out.map { outputKind($0.portType) } ?? "none", "name": out?.portName ?? "",
                "input": inp.map { outputKind($0.portType) } ?? "none",
                "outputPort": out?.portType.rawValue ?? "none", "inputPort": inp?.portType.rawValue ?? "none",
                "inputName": inp?.portName ?? "", "sampleRate": session.sampleRate,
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
    /// («AirPods Pro:supported,enabled»). Empty where the OS or the port lacks it (V2-956 T5).
    static func hqOf(_ ports: [AVAudioSessionPortDescription]) -> [String] {
        guard #available(iOS 26.0, *) else { return [] }
        return ports.compactMap { p in
            guard let hq = p.bluetoothMicrophoneExtension?.highQualityRecording else { return nil }
            return "\(p.portName):\(hq.isSupported ? "supported" : "unsupported"),\(hq.isEnabled ? "enabled" : "off")"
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
