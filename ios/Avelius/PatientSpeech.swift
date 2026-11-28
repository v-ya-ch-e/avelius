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
  private var watchdog: Task<Void, Never>?

  func receive(_ decibels: Float, at time: TimeInterval = ProcessInfo.processInfo.systemUptime) {
    guard time >= lastSample, decibels.isFinite else { return }
    lastSample = time
    // Map a conversational dynamic range to motion and suppress the room noise floor.
    let target = CGFloat(min(1, max(0, (decibels + 52) / 40)))
    let next = level + (target - level) * (target > level ? 0.74 : 0.36)
    if next > 0.012 { level = next } else if level != 0 { level = 0 }
    guard level > 0, watchdog == nil else { return }
    watchdog = Task { [weak self] in
      while !Task.isCancelled {
        do { try await Task.sleep(for: .milliseconds(120)) } catch { return }
        guard let self else { return }
        if self.level == 0 || ProcessInfo.processInfo.systemUptime - self.lastSample >= 0.115 {
          self.reset()
          return
        }
      }
    }
  }
  func reset() {
    lastSample = ProcessInfo.processInfo.systemUptime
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

/// Optional on-device playback for fictional patient lines in the offline preview.
@MainActor final class SampleSpeech: ObservableObject {
  let output = PatientOutput()
  @Published private(set) var active = false
  @Published private(set) var issue = ""
  private var synth: AVSpeechSynthesizer?
  private var player: AVAudioPlayer?
  private var generation = UUID()
  private var meterTask: Task<Void, Never>?
  private var ownsAudioSession = false
  private static let audioSessionQueue = DispatchQueue(
    label: "app.avelius.preview-audio-session", qos: .userInitiated)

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
          do { try self.playAudio(data) } catch { self.failed() }
        }
      } catch {
        Task { @MainActor in if self?.generation == request { self?.failed() } }
      }
    }
  }

  private func playAudio(_ data: Data) throws {
    player = try AVAudioPlayer(data: data)
    let request = generation
    ownsAudioSession = true
    Self.audioSessionQueue.async { [weak self] in
      do {
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.playback, mode: .spokenAudio)
        try session.setActive(true)
        Task { @MainActor in
          guard let self, self.generation == request else { return }
          self.startMetering()
        }
      } catch {
        Task { @MainActor in if self?.generation == request { self?.failed() } }
      }
    }
  }
  private func startMetering() {
    guard let player else { return }
    player.isMeteringEnabled = true
    guard player.play() else {
      failed()
      return
    }
    meterTask = Task { [weak self] in
      while !Task.isCancelled && player.isPlaying {
        player.updateMeters()
        self?.output.receive(player.averagePower(forChannel: 0))
        do { try await Task.sleep(for: .milliseconds(33)) } catch { return }
      }
      if !Task.isCancelled { self?.stop() }
    }
  }
  private func failed() {
    stop()
    issue = "The sample voice is unavailable on this device."
  }
  func stop() {
    generation = UUID()
    meterTask?.cancel()
    meterTask = nil
    synth?.stopSpeaking(at: .immediate)
    synth = nil
    player?.stop()
    player = nil
    if ownsAudioSession {
      Self.audioSessionQueue.async {
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
      }
      ownsAudioSession = false
    }
    active = false
    issue = ""
    output.reset()
  }
}
