import AVFoundation
import Combine
import Foundation

private final class LineNoise {
  private let engine = AVAudioEngine()
  private let player = AVAudioPlayerNode()
  private var prepared = false
  func setEnabled(_ enabled: Bool) {
    guard enabled else {
      player.stop()
      engine.stop()
      return
    }
    guard !player.isPlaying,
      let format = AVAudioFormat(standardFormatWithSampleRate: 24000, channels: 1),
      let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 72000)
    else { return }
    buffer.frameLength = buffer.frameCapacity
    guard let samples = buffer.floatChannelData?[0] else { return }
    var previous: Float = 0
    for index in 0..<Int(buffer.frameLength) {
      let value = Float.random(in: -1...1)
      let envelope: Float = (index % 39000 < 1100) ? 0.05 : 0.009
      samples[index] = (value - previous) * envelope
      previous = value
    }
    if !prepared {
      engine.attach(player)
      engine.connect(player, to: engine.mainMixerNode, format: format)
      prepared = true
    }
    do {
      try engine.start()
      player.scheduleBuffer(buffer, at: nil, options: .loops)
      player.play()
    } catch { engine.stop() }
  }
}

struct Caption: Identifiable {
  let id, speaker: String
  var text: String
  let start: Int
}

@MainActor final class Voice: ObservableObject {
  private var relay: LiveMedia?
  private let noise = LineNoise()
  private var attempt = ""
  private var accepting = false
  private var connected = false
  private var noiseEnabled = false
  let output = PatientOutput()
  @Published private(set) var captions: [Caption] = []
  @Published private(set) var interrupted = false
  @Published private(set) var muted = false
  @Published private(set) var message = ""
  @Published private(set) var started: Date?

  func connect(api: API, encounter: Encounter, continuing previous: Voice? = nil) async {
    attempt = encounter.id
    accepting = true
    captions = previous?.captions ?? []
    muted = previous?.muted ?? false
    noiseEnabled = previous?.noiseEnabled ?? noiseEnabled
    started = previous?.started
    let start = started ?? Date()
    do {
      let credential = try await api.fetch(
        "attempts/" + attempt + "/join", JoinCredential.self, method: "POST")
      try Task.checkCancellation()
      let media = LiveMedia(output: output)
      relay = media
      media.muted = muted
      media.caption = { [weak self] id, speaker, text in
        guard let self, self.accepting else { return }
        if let i = self.captions.firstIndex(where: { $0.id == id }) {
          self.captions[i].text = text
        } else {
          let offset = max(0, Int(Date().timeIntervalSince(start) * 1000))
          self.captions.append(Caption(id: id, speaker: speaker, text: text, start: offset))
        }
      }
      media.disconnected = { [weak self] in
        self?.connectionFailed("The connection was interrupted. Try reconnecting or finish the call.")
      }
      try await media.connect(credential, attempt: attempt)
      try Task.checkCancellation()
      guard !interrupted else { return }
      connected = true
      started = started ?? Date()
      noise.setEnabled(noiseEnabled)
    } catch {
      if !Task.isCancelled { connectionFailed(error.localizedDescription) }
    }
  }

  func provisionalTranscript(for attemptID: String) -> [SpokenTurn] {
    guard attemptID == attempt else { return [] }
    return captions.compactMap { caption in
      guard !caption.text.isEmpty else { return nil }
      return SpokenTurn(
        id: caption.id, speaker: caption.speaker, text: caption.text,
        finality: "provisional", delivery: "unverified", startMs: caption.start, interrupted: false)
    }
  }

  private func connectionFailed(_ reason: String) {
    guard accepting else { return }
    silence()
    interrupted = true
    message = reason
  }

  func setNoise(_ enabled: Bool) {
    noiseEnabled = enabled
    noise.setEnabled(enabled && connected)
  }

  func toggleMute() {
    muted.toggle()
    relay?.muted = muted
  }

  // Silence locally before any remote End or finalization work.
  func silence() {
    accepting = false
    connected = false
    output.reset()
    noise.setEnabled(false)
    relay?.silence()
  }

  func stop() async {
    silence()
    await relay?.stop()
  }
}
