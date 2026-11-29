import AVFoundation
import Combine
import Foundation
import UIKit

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
  private var stopJob: Task<Void, Never>?
  private var backgroundTask = UIBackgroundTaskIdentifier.invalid
  private let noise = LineNoise()
  private var attempt = ""
  private var accepting = false
  private var noiseEnabled = false
  let output = PatientOutput()
  @Published private(set) var captions: [Caption] = []
  @Published private(set) var interruption: CallInterruption?
  @Published private(set) var muted = false
  @Published private(set) var started: Date?
  @Published private(set) var connected = false
  @Published private(set) var objectivesCompleted = false
  var interrupted: Bool { interruption != nil }

  func connect(api: API, encounter: Encounter, continuing previous: Voice? = nil) async {
    attempt = encounter.id
    accepting = true
    captions = previous?.captions ?? []
    muted = previous?.muted ?? false
    noiseEnabled = previous?.noiseEnabled ?? noiseEnabled
    started = previous?.started
    let start = started ?? Date()
    do {
      let credential = try await api.joinCall(attempt, liveProgress: encounter.supportsLiveProgress)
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
      media.disconnected = { [weak self] interruption in self?.connectionFailed(interruption) }
      media.objectivesCompleted = { [weak self] in
        guard let self, self.accepting, encounter.supportsLiveProgress else { return }
        self.silence()
        self.objectivesCompleted = true
      }
      try await media.connect(credential, attempt: attempt)
      try Task.checkCancellation()
      guard accepting else { return }
      connected = true
      started = started ?? Date()
      noise.setEnabled(noiseEnabled)
    } catch {
      if !Task.isCancelled { connectionFailed(.from(error)) }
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

  private func connectionFailed(_ interruption: CallInterruption) {
    guard accepting else { return }
    silence()
    self.interruption = interruption
  }

  func setNoise(_ enabled: Bool) {
    noiseEnabled = enabled
    noise.setEnabled(enabled && connected)
  }

  func toggleMute() {
    muted.toggle()
    relay?.muted = muted
  }

  func pause(inBackground: Bool) {
    if accepting {
      _ = stopTransport()
      interruption = .audioPaused
    }
    guard inBackground, let stopJob, backgroundTask == .invalid else { return }
    // Keep the socket teardown alive briefly when iOS suspends the app.
    backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "Pause patient call") { [weak self] in
      self?.relay?.close()
      self?.endBackgroundTask()
    }
    Task {
      await stopJob.value
      endBackgroundTask()
    }
  }

  private func endBackgroundTask() {
    guard backgroundTask != .invalid else { return }
    UIApplication.shared.endBackgroundTask(backgroundTask)
    backgroundTask = .invalid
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
    await stopTransport().value
  }

  func waitForAudioTeardown() async {
    await relay?.waitForAudioTeardown()
  }

  private func stopTransport() -> Task<Void, Never> {
    if let stopJob { return stopJob }
    silence()
    let media = relay
    let job = Task<Void, Never> { await media?.stop() }
    stopJob = job
    return job
  }
}
