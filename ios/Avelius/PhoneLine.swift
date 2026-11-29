import AVFoundation
import AudioToolbox

/// In-place processing of the live player's mono output, after its playout and meter tap.
final class PhoneLineUnit: AUAudioUnit {
  static let sampleRate = 24_000.0
  private static let enabledAddress: AUParameterAddress = 0
  private static let component = AudioComponentDescription(
    componentType: kAudioUnitType_Effect, componentSubType: 0x70686F6E, // 'phon'
    componentManufacturer: 0x4176656C, componentFlags: 0, componentFlagsMask: 0) // 'Avel'
  private static let registration: Void = {
    registerSubclass(PhoneLineUnit.self, as: component, name: "Avelius: Phone Line", version: 1)
  }()

  static func makeNode() -> AVAudioUnitEffect {
    _ = registration
    return AVAudioUnitEffect(audioComponentDescription: component)
  }

  static func setEnabled(_ enabled: Bool, on node: AVAudioUnitEffect) {
    node.auAudioUnit.scheduleParameterBlock(AUEventSampleTimeImmediate, 0, enabledAddress, enabled ? 1 : 0)
  }

  private final class RenderState {
    var processor = PhoneLineProcessor()
    var storage: UnsafeMutablePointer<Float>?
    var capacity: AUAudioFrameCount = 0
  }

  private let render = RenderState()
  private var inputs: AUAudioUnitBusArray!
  private var outputs: AUAudioUnitBusArray!
  override var inputBusses: AUAudioUnitBusArray { inputs }
  override var outputBusses: AUAudioUnitBusArray { outputs }

  override init(componentDescription: AudioComponentDescription,
    options: AudioComponentInstantiationOptions = []) throws
  {
    let format = AVAudioFormat(standardFormatWithSampleRate: Self.sampleRate, channels: 1)!
    let input = try AUAudioUnitBus(format: format)
    let output = try AUAudioUnitBus(format: format)
    try super.init(componentDescription: componentDescription, options: options)
    inputs = AUAudioUnitBusArray(audioUnit: self, busType: .input, busses: [input])
    outputs = AUAudioUnitBusArray(audioUnit: self, busType: .output, busses: [output])
    let enabled = AUParameterTree.createParameter(
      withIdentifier: "enabled", name: "Phone line", address: Self.enabledAddress, min: 0, max: 1,
      unit: .boolean, unitName: nil, flags: [.flag_IsWritable], valueStrings: nil,
      dependentParameters: nil)
    parameterTree = AUParameterTree.createTree(withChildren: [enabled])
  }

  override func allocateRenderResources() throws {
    let format = outputs[0].format
    guard inputs[0].format == format, format.sampleRate == Self.sampleRate,
      format.channelCount == 1, format.commonFormat == .pcmFormatFloat32
    else { throw NSError(domain: NSOSStatusErrorDomain, code: Int(kAudioUnitErr_FormatNotSupported)) }
    try super.allocateRenderResources()
    render.capacity = maximumFramesToRender
    render.storage = .allocate(capacity: Int(render.capacity))
  }

  override func deallocateRenderResources() {
    super.deallocateRenderResources()
    render.storage?.deallocate()
    render.storage = nil
    render.capacity = 0
    render.processor.clearSignal()
  }

  override var internalRenderBlock: AUInternalRenderBlock {
    let render = render
    let enabledAddress = Self.enabledAddress
    return { flags, time, frames, _, output, events, pullInput in
      guard frames <= render.capacity else { return kAudioUnitErr_TooManyFramesToProcess }
      guard let pullInput else { return kAudioUnitErr_NoConnection }

      // The app schedules immediate parameter events. Consume them on the audio thread.
      var event = events
      while let current = event {
        if current.pointee.head.eventType == .parameter,
          current.pointee.parameter.parameterAddress == enabledAddress
        {
          render.processor.enabled = current.pointee.parameter.value >= 0.5
        }
        event = current.pointee.head.next.map { UnsafePointer($0) }
      }

      if output.pointee.mBuffers.mData == nil {
        guard let storage = render.storage else { return kAudioUnitErr_Uninitialized }
        output.pointee.mBuffers.mData = UnsafeMutableRawPointer(storage)
        output.pointee.mBuffers.mDataByteSize = frames * UInt32(MemoryLayout<Float>.size)
      }
      let status = pullInput(flags, time, frames, 0, output)
      guard status == noErr else { return status }
      if flags.pointee.contains(.unitRenderAction_OutputIsSilence) {
        render.processor.clearSignal()
      } else if let samples = output.pointee.mBuffers.mData?.assumingMemoryBound(to: Float.self) {
        render.processor.process(samples, count: Int(frames))
      }
      return noErr
    }
  }
}

private struct PhoneLineProcessor {
  var enabled = false
  private var mix: Float = 0
  private var bass: Float = 0
  private var speechLow: Float = 0
  private var speechBand: Float = 0
  private var speechPeak: Float = 0
  private var noiseLow: Float = 0
  private var noiseBass: Float = 0
  private var interference: Float = 0
  private var untilInterference: Int
  private var interferenceSamples = 0
  private var random = UInt64.random(in: .min ... .max)

  init() {
    untilInterference = 72_000 + Int(random >> 32) % 96_000
  }

  mutating func clearSignal() {
    mix = enabled ? 1 : 0
    bass = 0
    speechLow = 0
    speechBand = 0
    speechPeak = 0
    noiseLow = 0
    noiseBass = 0
  }

  mutating func process(_ samples: UnsafeMutablePointer<Float>, count: Int) {
    guard enabled || mix > 0 else { return }
    for index in 0..<count {
      // Fade between the untouched input and the phone signal over 20 ms.
      mix = enabled ? min(1, mix + 1 / 480) : max(0, mix - 1 / 480)
      if mix == 0 {
        clearSignal()
        return
      }

      untilInterference -= 1
      if untilInterference == 0 {
        untilInterference = 120_000 + Int(random >> 32) % 120_000
        interferenceSamples = 1_920 + Int(random >> 32) % 2_400
      }
      let fading: Float = interferenceSamples > 0 ? 1 : 0
      interference += 0.004 * (fading - interference)
      interferenceSamples = max(0, interferenceSamples - 1)

      let dry = samples[index]
      // A high-pass near 270 Hz and two low-pass stages give speech a narrow phone band.
      bass += 0.068 * (dry - bass)
      let lowPass = 0.66 - 0.39 * interference
      speechLow += lowPass * (dry - bass - speechLow)
      speechBand += lowPass * (speechLow - speechBand)
      let voice = 1.2 * speechBand / (1 + 0.55 * abs(speechBand))

      // Band-limit the hiss and keep it beneath speech. Silence between replies stays quiet.
      random = random &* 6_364_136_223_846_793_005 &+ 1_442_695_040_888_963_407
      let white = Float(random >> 40) / 8_388_608 - 1
      noiseLow += 0.43 * (white - noiseLow)
      noiseBass += 0.075 * (noiseLow - noiseBass)
      speechPeak = max(abs(dry), speechPeak * 0.997)
      let hiss = (noiseLow - noiseBass) * min(1, speechPeak * 24) * (0.009 + 0.026 * interference)
      let wet = max(-1, min(1, voice * (1 - 0.21 * interference) + hiss))
      samples[index] = dry + (wet - dry) * mix
    }
  }
}
