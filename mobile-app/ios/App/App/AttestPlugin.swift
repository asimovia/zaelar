import Capacitor
import CryptoKit
import DeviceCheck
import Foundation

/// Device attestation for opening an account from the app (App Attest).
///
/// A server that lets the app open an account before its email is proven has to know the request comes from this app
/// on a real device, not from a script. `attest({ nonce })` makes a key in the Secure Enclave and asks Apple to certify
/// it for this app, with the server's one-use `nonce` sealed in (clientDataHash = SHA-256 of the nonce). The server
/// checks the certificate chain against Apple's App Attestation root.
///
/// Returns `{ keyId, attestation }` (both base64), or rejects with `unsupported` (simulator, old device) — the page then
/// takes the email-link road. A new key every time: one attestation opens one account, so a key is never reused.
/// Needs the `com.apple.developer.devicecheck.appattest-environment` entitlement and App Attest on the App ID.
@objc(AttestPlugin)
public class AttestPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "AttestPlugin"
    public let jsName = "ZaelarAttest"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "isSupported", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "attest", returnType: CAPPluginReturnPromise),
    ]

    @objc func isSupported(_ call: CAPPluginCall) {
        call.resolve(["supported": DCAppAttestService.shared.isSupported])
    }

    @objc func attest(_ call: CAPPluginCall) {
        let service = DCAppAttestService.shared
        guard service.isSupported else { return call.reject("unsupported", "unsupported") }
        guard let nonce = call.getString("nonce"), !nonce.isEmpty else { return call.reject("nonce required", "bad_request") }
        service.generateKey { keyId, error in
            guard let keyId = keyId, error == nil else {
                return call.reject(error?.localizedDescription ?? "generateKey failed", "attest_failed")
            }
            let clientDataHash = Data(SHA256.hash(data: Data(nonce.utf8)))
            service.attestKey(keyId, clientDataHash: clientDataHash) { attestation, error in
                guard let attestation = attestation, error == nil else {
                    return call.reject(error?.localizedDescription ?? "attestKey failed", "attest_failed")
                }
                call.resolve(["keyId": keyId, "attestation": attestation.base64EncodedString()])
            }
        }
    }
}
