// First in the one script of the frame, so that no realm that can run the script runs it without this. The policy of the document
// closes every request; it does not close WebRTC (measured), and this does.
for (const name of ["RTCPeerConnection", "webkitRTCPeerConnection", "RTCDataChannel", "RTCIceTransport"]) {
  try { delete window[name] } catch { /* the definition below is what counts */ }
  Object.defineProperty(window, name, { value: undefined, configurable: false, writable: false })
}
