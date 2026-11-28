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
    guard Double(frames) >= buffer.format.sampleRate / 60 else { return }
    let decibels = 10 * log10(max(squares / Float(samples), 0.00000001))
    report?(decibels, ProcessInfo.processInfo.systemUptime)
    frames = 0
    samples = 0
    squares = 0
  }
}

/// A critically damped envelope keeps both size and velocity continuous when
/// a new audio window changes the target. The view samples it on its own clock.
private struct SpeechEnvelope {
  var level = 0.0
  var velocity = 0.0

  func advanced(toward target: Double, by seconds: Double) -> Self {
    guard seconds > 0 else { return self }
    let rate = 32.0
    let offset = level - target
    let slope = velocity + rate * offset
    let decay = exp(-rate * seconds)
    return Self(
      level: target + (offset + slope * seconds) * decay,
      velocity: (velocity - rate * slope * seconds) * decay)
  }
}

struct OrbFrame {
  let level, scale, angle: Double
}

@MainActor final class PatientOutput {
  private var envelope = SpeechEnvelope()
  private var target = 0.0
  private var lastSample: TimeInterval?
  private var speechTravel = 0.0
  // Short callback gaps are normal. Release automatically if output falls silent.
  private let hold: TimeInterval = 0.09

  func receive(_ decibels: Float, at time: TimeInterval = ProcessInfo.processInfo.systemUptime) {
    guard decibels.isFinite, time.isFinite, time > (lastSample ?? -.infinity) else { return }
    advance(to: time)
    let normalized = min(1, max(0, Double(decibels + 54) / 45))
    target = pow(normalized, 0.91)
  }

  private func projected(at time: TimeInterval) -> (envelope: SpeechEnvelope, travel: Double) {
    let elapsed = max(0, time - (lastSample ?? time))
    let voiced = min(elapsed, hold)
    let next = envelope.advanced(toward: target, by: voiced)
      .advanced(toward: 0, by: elapsed - voiced)
    return (next, speechTravel + target * voiced)
  }

  private func advance(to time: TimeInterval) {
    (envelope, speechTravel) = projected(at: time)
    lastSample = time
  }

  func frame(at time: TimeInterval = ProcessInfo.processInfo.systemUptime) -> OrbFrame {
    let motion = projected(at: time)
    let level = motion.envelope.level < 0.001 ? 0 : min(1, motion.envelope.level)
    let beat = sin(time * (2 * .pi / 3.2) + 6.5 * motion.travel)
    let scale = 1 + 0.28 * level + (0.03 + 0.075 * level) * beat
    let angle = time * (2 * .pi / 12) + 5.4 * motion.travel
    return OrbFrame(level: level, scale: scale, angle: angle)
  }

  func reset() {
    advance(to: ProcessInfo.processInfo.systemUptime)
    envelope = SpeechEnvelope()
    target = 0
  }
}

/// Short RMS windows indexed by the sample player's playhead. Decoding once
/// keeps codec buffering and the audio player's meter ballistics out of the animation.
struct SampleEnvelope {
  let decibels: [Float]
  private let windowsPerSecond: Double

  init(url: URL) throws {
    let file = try AVAudioFile(forReading: url, commonFormat: .pcmFormatFloat32, interleaved: false)
    let frames = AVAudioFrameCount(max(1, (file.processingFormat.sampleRate / 60).rounded()))
    guard let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: frames)
    else { throw CocoaError(.fileReadCorruptFile) }
    windowsPerSecond = file.processingFormat.sampleRate / Double(frames)
    var windows = [Float]()
    while file.framePosition < file.length {
      try file.read(into: buffer, frameCount: frames)
      guard let data = buffer.floatChannelData, buffer.frameLength > 0 else { break }
      var power: Float = 0
      for channel in 0..<Int(buffer.format.channelCount) {
        var value: Float = 0
        vDSP_measqv(data[channel], 1, &value, vDSP_Length(buffer.frameLength))
        power += value
      }
      windows.append(10 * log10(max(0.00000001, power / Float(buffer.format.channelCount))))
    }
    guard !windows.isEmpty else { throw CocoaError(.fileReadCorruptFile) }
    decibels = windows
  }

  func level(at seconds: TimeInterval) -> Float {
    let index = Int(floor(seconds * windowsPerSecond))
    return decibels.indices.contains(index) ? decibels[index] : -80
  }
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
    _ url: URL, meter: @escaping @Sendable (Float, TimeInterval) -> Void,
    completed: @escaping @Sendable (Bool) -> Void
  ) {
    Self.queue.async { [self] in
      Self.owner?.clear()
      do {
        let envelope = try SampleEnvelope(url: url)
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.playback, mode: .spokenAudio)
        try session.setActive(true)
        Self.owner = self
        let player = try AVAudioPlayer(contentsOf: url)
        self.player = player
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
          meter(envelope.level(at: player.currentTime), ProcessInfo.processInfo.systemUptime)
        }
        timer.schedule(deadline: .now(), repeating: .milliseconds(17))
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
  private var generation = UUID()

  func play(_ turn: SpokenTurn) {
    stop()
    guard turn.speaker == "patient", turn.delivery == "sample",
      let url = Bundle.main.url(
        forResource: turn.id, withExtension: "m4a", subdirectory: "SampleAudio")
    else {
      finish(false)
      return
    }
    active = true
    let request = generation
    playback.start(url) { [weak self] level, time in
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
  private func finish(_ success: Bool) {
    if success {
      // The clip ended naturally. Let its last syllable release into the idle pulse.
      generation = UUID()
      active = false
    } else {
      stop()
      issue = "The sample voice is unavailable on this device."
    }
  }
  func stop() {
    generation = UUID()
    playback.stop()
    active = false
    issue = ""
    output.reset()
  }
}
