import AVFoundation
import Accelerate
import Combine
import ElevenLabs

/// The SDK supplies decoded patient output on its serial remote audio callback.
final class PatientAudioMeter: ConversationAudioObserver, @unchecked Sendable {
  var report: (@Sendable (Float, TimeInterval) -> Void)?
  private var squares: Float = 0
  private var samples = 0
  private var frames = 0

  func didReceive(_ buffer: AVAudioPCMBuffer) {
    let count = Int(buffer.frameLength)
    let channels = Int(buffer.format.channelCount)
    guard count > 0, channels > 0 else { return }
    let lanes = buffer.format.isInterleaved ? 1 : channels
    let length = buffer.format.isInterleaved ? count * channels : count
    if let data = buffer.floatChannelData {
      for c in 0..<lanes {
        var sum: Float = 0
        vDSP_svesq(data[c], 1, &sum, vDSP_Length(length))
        squares += sum
      }
    } else if let data = buffer.int16ChannelData {
      for c in 0..<lanes {
        for i in 0..<length {
          let value = Float(data[c][i]) / 32768
          squares += value * value
        }
      }
    } else if let data = buffer.int32ChannelData {
      for c in 0..<lanes {
        for i in 0..<length {
          let value = Float(data[c][i]) / 2_147_483_648
          squares += value * value
        }
      }
    } else {
      return
    }
    samples += count * channels
    frames += count
    guard Double(frames) >= buffer.format.sampleRate / 30 else { return }
    let decibels = 10 * log10(max(squares / Float(samples), 0.00000001))
    report?(decibels, ProcessInfo.processInfo.systemUptime)
    frames = 0
    samples = 0
    squares = 0
  }
}

@MainActor final class PatientOutput: ObservableObject {
  @Published private(set) var level: CGFloat = 0
  private var lastSample: TimeInterval = 0
  private var envelopeTime: TimeInterval = 0
  private var watchdog: Task<Void, Never>?

  func receive(_ decibels: Float, at time: TimeInterval = ProcessInfo.processInfo.systemUptime) {
    guard time > lastSample, decibels.isFinite else { return }
    lastSample = time
    let normalized = min(1, max(0, Double(decibels + 55) / 38))
    advance(toward: pow(normalized, 0.82), at: time)
    guard level > 0, watchdog == nil else { return }
    watchdog = Task { [weak self] in
      while !Task.isCancelled {
        do { try await Task.sleep(for: .milliseconds(33)) } catch { return }
        guard let self else { return }
        let now = ProcessInfo.processInfo.systemUptime
        if now - self.lastSample > 0.065 { self.advance(toward: 0, at: now) }
        if self.level == 0 {
          self.watchdog = nil
          return
        }
      }
    }
  }

  private func advance(toward target: Double, at time: TimeInterval) {
    let elapsed = envelopeTime == 0 ? 0.05 : min(0.1, max(0, time - envelopeTime))
    envelopeTime = max(time, envelopeTime)
    let response = target > level ? 0.044 : 0.17
    let next = level + (target - level) * (1 - exp(-elapsed / response))
    let value = next > 0.008 ? next : 0
    if value != level { level = value }
  }

  func reset() {
    lastSample = ProcessInfo.processInfo.systemUptime
    envelopeTime = 0
    if level != 0 { level = 0 }
    watchdog?.cancel()
    watchdog = nil
  }
}

/// The speech writer delivers successive PCM buffers, followed by a zero-length buffer.
private final class RenderedLine: @unchecked Sendable {
  private let url = FileManager.default.temporaryDirectory.appendingPathComponent(
    UUID().uuidString + ".caf")
  private var file: AVAudioFile?
  func append(_ buffer: AVAudioBuffer) throws -> Data? {
    guard let pcm = buffer as? AVAudioPCMBuffer else { throw CocoaError(.fileReadCorruptFile) }
    if pcm.frameLength == 0 {
      file = nil
      return try Data(contentsOf: url)
    }
    if file == nil {
      file = try AVAudioFile(
        forWriting: url, settings: pcm.format.settings, commonFormat: pcm.format.commonFormat,
        interleaved: pcm.format.isInterleaved)
    }
    try file?.write(from: pcm)
    return nil
  }
  deinit { try? FileManager.default.removeItem(at: url) }
}

/// AVAudioPlayer can activate the audio session inside play(). Confine the whole
/// player lifecycle to the same serial queue as session configuration and metering.
private final class PreviewPlayback: @unchecked Sendable {
  private static let queue = DispatchQueue(
    label: "app.avelius.preview-playback", qos: .userInitiated)
  private static weak var owner: PreviewPlayback?
  private var player: AVAudioPlayer?
  private var timer: DispatchSourceTimer?

  func start(
    _ data: Data, meter: @escaping @Sendable (Float, TimeInterval) -> Void,
    completed: @escaping @Sendable (Bool) -> Void
  ) {
    Self.queue.async { [self] in
      Self.owner?.clear()
      do {
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.playback, mode: .spokenAudio)
        try session.setActive(true)
        Self.owner = self
        let player = try AVAudioPlayer(data: data)
        self.player = player
        player.isMeteringEnabled = true
        guard player.play() else {
          self.clear()
          completed(false)
          return
        }
        let timer = DispatchSource.makeTimerSource(queue: Self.queue)
        self.timer = timer
        timer.setEventHandler { [weak self] in
          guard let self, let player = self.player else { return }
          guard player.isPlaying else {
            self.clear()
            completed(true)
            return
          }
          player.updateMeters()
          meter(player.averagePower(forChannel: 0), ProcessInfo.processInfo.systemUptime)
        }
        timer.schedule(deadline: .now(), repeating: .milliseconds(33))
        timer.resume()
      } catch {
        self.clear()
        completed(false)
      }
    }
  }

  func stop() { Self.queue.async { self.clear() } }

  private func clear() {
    timer?.cancel()
    timer = nil
    player?.stop()
    player = nil
    if Self.owner === self {
      Self.owner = nil
      try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }
  }
}

/// Optional on-device playback for fictional patient lines in the offline preview.
@MainActor final class SampleSpeech: ObservableObject {
  let output = PatientOutput()
  @Published private(set) var active = false
  @Published private(set) var issue = ""
  private let playback = PreviewPlayback()
  private var synth: AVSpeechSynthesizer?
  private var generation = UUID()

  func play(_ text: String) {
    stop()
    active = true
    let request = generation
    let writer = AVSpeechSynthesizer()
    synth = writer
    let line = RenderedLine()
    let utterance = AVSpeechUtterance(string: text)
    utterance.voice = AVSpeechSynthesisVoice(language: "en-US")
    writer.write(utterance) { [weak self] buffer in
      do {
        guard let data = try line.append(buffer) else { return }
        Task { @MainActor in
          guard let self, self.generation == request else { return }
          self.playback.start(data) { [weak self] level, time in
            Task { @MainActor in
              guard let self, self.generation == request else { return }
              self.output.receive(level, at: time)
            }
          } completed: { [weak self] success in
            Task { @MainActor in
              guard let self, self.generation == request else { return }
              self.finish(success)
            }
          }
        }
      } catch {
        Task { @MainActor in if self?.generation == request { self?.finish(false) } }
      }
    }
  }
  private func finish(_ success: Bool) {
    stop()
    if !success { issue = "The sample voice is unavailable on this device." }
  }
  func stop() {
    generation = UUID()
    playback.stop()
    synth?.stopSpeaking(at: .immediate)
    synth = nil
    active = false
    issue = ""
    output.reset()
  }
}
