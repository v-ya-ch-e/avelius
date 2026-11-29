import AVFoundation

@main struct VerifyPhoneLine {
  private static let sampleRate = PhoneLineUnit.sampleRate
  private static let window = 480
  private static let frequencies = [100.0, 1_100.0, 7_000.0]

  static func main() throws {
    let format = AVAudioFormat(standardFormatWithSampleRate: sampleRate, channels: 1)!
    let engine = AVAudioEngine()
    let player = AVAudioPlayerNode()
    let effect = PhoneLineUnit.makeNode()
    engine.attach(player)
    engine.attach(effect)
    engine.connect(player, to: effect, format: format)
    engine.connect(effect, to: engine.mainMixerNode, format: format)
    try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: AVAudioFrameCount(window))
    try engine.start()
    defer { engine.stop() }
    player.play()

    let output = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(window))!
    func render() throws -> [Float] {
      let status = try engine.renderOffline(AVAudioFrameCount(window), to: output)
      precondition(status == .success && output.frameLength == AVAudioFrameCount(window))
      return Array(UnsafeBufferPointer(start: output.floatChannelData![0], count: window))
    }

    PhoneLineUnit.setEnabled(true, on: effect)
    let waiting = try render()
    precondition(isSilent(waiting), "A waiting patient should be silent")
    PhoneLineUnit.setEnabled(false, on: effect)
    _ = try render()
    player.stop()

    let input = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(sampleRate * 10))!
    input.frameLength = input.frameCapacity
    let gains: [Float] = [0.16, 0.24, 0.11]
    for index in 0..<Int(input.frameLength) {
      input.floatChannelData![0][index] = zip(frequencies, gains).reduce(0) { total, band in
        total + band.1 * sine(band.0, at: index)
      }
    }
    // Queue the first buffer before play so the dry window starts at source sample zero.
    player.scheduleBuffer(input)
    player.play()
    let dry = try render()
    precondition(matches(dry, input: input), "The default path must preserve source samples")

    PhoneLineUnit.setEnabled(true, on: effect)
    let fadeIn = try render()
    precondition(zip(fadeIn.prefix(8), dry.prefix(8)).allSatisfy { abs($0 - $1) < 0.02 })
    let wet = try render()
    precondition(amplitude(wet, at: frequencies[0]) < gains[0] * 0.55, "The phone band should reduce bass")
    let voice = amplitude(wet, at: frequencies[1])
    precondition(voice > gains[1] * 0.75, "Speech frequencies should stay audible")
    precondition(amplitude(wet, at: frequencies[2]) < gains[2] * 0.35, "The phone band should reduce treble")
    let next = try render()
    precondition(zip(wet, next).contains { abs($0 - $1) > 0.001 }, "Hiss should vary between identical input windows")

    var dippedWindows = 0
    var longestDip = 0
    for _ in 0..<375 {
      let samples = try render()
      precondition(samples.allSatisfy { $0.isFinite && abs($0) <= 1 }, "Output should stay bounded")
      if amplitude(samples, at: frequencies[1]) < voice * 0.75 {
        dippedWindows += 1
        longestDip = max(longestDip, dippedWindows)
      } else {
        dippedWindows = 0
      }
    }
    precondition((2...12).contains(longestDip), "Line interference should dip briefly and recover")

    PhoneLineUnit.setEnabled(false, on: effect)
    _ = try render()
    let clear = try render()
    precondition(matches(clear, input: input), "The existing queued reply should return to clear audio")

    PhoneLineUnit.setEnabled(true, on: effect)
    _ = try render()
    player.stop()
    let stopped = try render()
    precondition(isSilent(stopped), "Stopping the patient should also stop the phone effect")
    print("Phone line verified with offline AVAudioEngine playback.")
  }

  private static func sine(_ frequency: Double, at index: Int) -> Float {
    Float(sin(2 * .pi * frequency * Double(index) / sampleRate))
  }

  private static func amplitude(_ samples: [Float], at frequency: Double) -> Float {
    var inPhase: Float = 0
    var quadrature: Float = 0
    for (index, sample) in samples.enumerated() {
      let phase = 2 * .pi * frequency * Double(index) / sampleRate
      inPhase += sample * Float(sin(phase))
      quadrature += sample * Float(cos(phase))
    }
    return 2 * hypot(inPhase, quadrature) / Float(samples.count)
  }

  private static func matches(_ samples: [Float], input: AVAudioPCMBuffer) -> Bool {
    samples.indices.allSatisfy { abs(samples[$0] - input.floatChannelData![0][$0]) < 0.000_001 }
  }

  private static func isSilent(_ samples: [Float]) -> Bool {
    samples.allSatisfy { abs($0) < 0.000_001 }
  }
}
