import AVFoundation
import Foundation

/// Avelius v2 uses 24 kHz mono PCM in both directions. The server owns the provider session.
@MainActor final class LiveMedia {
  private static let teardownQueue = DispatchQueue(label: "app.avelius.live-audio-teardown", qos: .default)
  private let engine = AVAudioEngine()
  private let player = AVAudioPlayerNode()
  private let format = AVAudioFormat(standardFormatWithSampleRate: PhoneLineUnit.sampleRate, channels: 1)!
  private lazy var phoneLine = PhoneLineUnit.makeNode()
  private let meter = PatientAudioMeter()
  private var socket: URLSessionWebSocketTask?
  private var reader: Task<Void, Never>?
  private var writer: Task<Void, Never>?
  private var capture: Task<Void, Never>?
  private var heartbeat: Task<Void, Never>?
  private var outgoing: AsyncStream<String>.Continuation?
  private var pongsPending = 0
  private var receiptBarrier: AsyncStream<Void>.Continuation?
  private var inputTap = false
  private var outputTap = false
  private var ownsAudioSession = false
  private var audioTeardown: Task<Void, Never>?
  private var active = false
  private var micSequence = 0
  private var bargeIn = SpeechOnset()
  var noiseEnabled = false {
    didSet {
      guard active, engine.isRunning, noiseEnabled != oldValue else { return }
      PhoneLineUnit.setEnabled(noiseEnabled, on: phoneLine)
    }
  }
  var muted = false {
    didSet {
      guard muted != oldValue else { return }
      bargeIn = SpeechOnset()
      if active && inputTap { engine.inputNode.isVoiceProcessingInputMuted = muted }
    }
  }
  var caption: (String, String, String, Int?) -> Void = { _, _, _, _ in }
  var disconnected: (CallInterruption) -> Void = { _ in }
  var objectivesCompleted: () -> Void = {}
  private struct Segment {
    let start: Int64, offset: Int, length: Int
  }
  private struct Item {
    var segments: [Segment] = []
    var queued = 0, played = 0
    var end: Int?
  }
  private var items: [String: Item] = [:]
  private var stopped = Set<String>()
  private var tail: Int64 = 0
  private var audioGeneration = 0
  private let output: PatientOutput
  private let origin: URL
  private var routeObserver: NSObjectProtocol?
  private var configurationObserver: NSObjectProtocol?

  init(output: PatientOutput, origin: URL = API.mediaOrigin) {
    self.origin = origin
    self.output = output
    meter.report = { [weak self] db, time in
      Task { @MainActor in
        guard let self, self.active, !self.items.isEmpty else { return }
        self.output.receive(db, at: time)
      }
    }
  }

  func connect(_ join: JoinCredential, attempt: String) async throws {
    guard join.transport == "avelius.media.v2", !join.ticket.isEmpty,
      UUID(uuidString: attempt) != nil, join.mediaPath == "/v2/attempts/" + attempt + "/media",
      let url = URL(string: join.mediaPath, relativeTo: origin)?.absoluteURL
    else {
      throw ClientError(message: "The voice admission is invalid.")
    }
    let session = URLSession(configuration: .ephemeral, delegate: MediaOrigin(), delegateQueue: nil)
    defer { session.finishTasksAndInvalidate() }
    let ws = session.webSocketTask(with: url, protocols: ["avelius.media.v2"])
    ws.maximumMessageSize = 1_048_576
    socket = ws
    ws.resume()
    let admissionTimeout = Task {
      do { try await Task.sleep(for: .seconds(30)) } catch { return }
      ws.cancel(with: .goingAway, reason: nil)
    }
    defer { admissionTimeout.cancel() }
    do {
      try await ws.send(.string(try Self.json(["type": "admit", "ticket": join.ticket])))
      let ready = try await Self.message(ws)
      try Task.checkCancellation()
      guard ready["type"] as? String == "ready", socket === ws else {
        throw ClientError(message: "The patient could not join.")
      }
      let channel = AsyncStream<String>.makeStream(bufferingPolicy: .bufferingOldest(64))
      outgoing = channel.continuation
      active = true
      writer = Task { [weak self] in
        do { for await frame in channel.stream { try await ws.send(.string(frame)) } } catch {
          self?.lost()
        }
      }
      configurationObserver = NotificationCenter.default.addObserver(
        forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main
      ) { [weak self] _ in
        Task { @MainActor in
          guard let self, self.active, !self.engine.isRunning else { return }
          do { try self.restoreIdleEngine() } catch { self.lost() }
        }
      }
      try startAudio()
      routeObserver = NotificationCenter.default.addObserver(forName: AVAudioSession.routeChangeNotification,
        object: nil, queue: .main) { [weak self] note in
        guard let value = note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt,
          let reason = AVAudioSession.RouteChangeReason(rawValue: value),
          reason == .oldDeviceUnavailable || reason == .newDeviceAvailable else { return }
        Task { @MainActor in self?.lost() }
      }
      reader = Task { [weak self] in
        do {
          while !Task.isCancelled {
            let message = try await Self.message(ws)
            try self?.receive(message)
          }
        } catch { self?.lost() }
      }
      heartbeat = Task { [weak self] in
        while !Task.isCancelled {
          do { try await Task.sleep(for: .seconds(4)) } catch { return }
          guard let self, self.active else { return }
          guard self.pongsPending == 0, self.enqueuePing() else {
            self.lost()
            return
          }
        }
      }
    } catch {
      close()
      throw error
    }
  }

  private static func json(_ fields: [String: Any]) throws -> String {
    String(decoding: try JSONSerialization.data(withJSONObject: fields), as: UTF8.self)
  }
  private static func message(_ ws: URLSessionWebSocketTask) async throws -> [String: Any] {
    let bytes: Data
    switch try await ws.receive() {
    case .string(let text): bytes = Data(text.utf8)
    case .data(let data): bytes = data
    @unknown default: throw ClientError(message: "Unsupported voice message.")
    }
    guard let value = try JSONSerialization.jsonObject(with: bytes) as? [String: Any] else {
      throw ClientError(message: "Invalid voice message.")
    }
    return value
  }

  private func send(_ value: [String: Any]) {
    guard active, let text = try? Self.json(value) else { return }
    if case .dropped = outgoing?.yield(text) { lost() }
  }
  private func enqueuePing() -> Bool {
    guard case .enqueued = outgoing?.yield(#"{"type":"ping"}"#) else { return false }
    pongsPending += 1
    return true
  }

  private func lost(_ interruption: CallInterruption = .connectionLost) {
    receiptBarrier?.finish()
    guard active else { return }
    close()
    disconnected(interruption)
  }

  private func startAudio() throws {
    let audio = AVAudioSession.sharedInstance()
    try audio.setCategory(
      .playAndRecord, mode: .voiceChat, options: [.defaultToSpeaker, .allowBluetoothHFP])
    try audio.setActive(true)
    ownsAudioSession = true
    let input = engine.inputNode
    try input.setVoiceProcessingEnabled(true)
    // iOS shares voice-processing mute across engines, including the previous call's engine.
    input.isVoiceProcessingInputMuted = muted
    let native = input.outputFormat(forBus: 0)
    guard native.sampleRate > 0, native.channelCount > 0,
      let pcm = AVAudioFormat(
        commonFormat: .pcmFormatInt16, sampleRate: 24_000, channels: 1, interleaved: true),
      let converter = AVAudioConverter(from: native, to: pcm)
    else {
      throw ClientError(message: "The microphone has no usable audio route.")
    }
    engine.attach(player)
    engine.attach(phoneLine)
    engine.connect(player, to: phoneLine, format: format)
    engine.connect(phoneLine, to: engine.mainMixerNode, format: format)
    let meter = meter
    player.installTap(onBus: 0, bufferSize: 480, format: format) { buffer, _ in
      meter.didReceive(buffer)
    }
    outputTap = true
    let channel = AsyncStream<Data>.makeStream(bufferingPolicy: .bufferingOldest(32))
    input.installTap(onBus: 0, bufferSize: 960, format: native) { buffer, _ in
      let capacity =
        AVAudioFrameCount(ceil(Double(buffer.frameLength) * 24_000 / native.sampleRate)) + 16
      guard let converted = AVAudioPCMBuffer(pcmFormat: pcm, frameCapacity: capacity) else {
        return
      }
      var supplied = false
      var error: NSError?
      let status = converter.convert(to: converted, error: &error) { _, state in
        if supplied {
          state.pointee = .noDataNow
          return nil
        }
        supplied = true
        state.pointee = .haveData
        return buffer
      }
      guard status != .error, let samples = converted.int16ChannelData?[0] else {
        channel.continuation.finish()
        return
      }
      for i in stride(from: 0, to: Int(converted.frameLength), by: 480) {
        let bytes = Data(bytes: samples + i, count: 2 * min(480, Int(converted.frameLength) - i))
        if case .dropped = channel.continuation.yield(bytes) {
          channel.continuation.finish()
          break
        }
      }
    }
    inputTap = true
    try engine.start()
    PhoneLineUnit.setEnabled(noiseEnabled, on: phoneLine)
    player.play()
    capture = Task { [weak self] in
      for await frame in channel.stream {
        guard let self, self.active else { return }
        // Live advances its listening clock on every capture frame, including silence.
        let pcm = self.muted ? Data(count: frame.count) : frame
        if !self.muted, self.bargeIn.began(in: frame),
          self.items.values.contains(where: { $0.played < $0.queued })
        {
          self.cutoff()
        }
        self.send(["type": "audio", "seq": self.micSequence, "pcm": pcm.base64EncodedString()])
        self.micSequence += 1
      }
      if !Task.isCancelled { self?.lost() }
    }
  }

  // Voice processing can renegotiate the hardware format immediately after engine.start().
  // Resume an idle graph. A graph reset with queued audio has lost its reliable playout clock.
  private func restoreIdleEngine() throws {
    guard !engine.isRunning else { return }
    guard items.isEmpty else { throw ClientError(message: "Audio playback was interrupted.") }
    player.stop()
    tail = 0
    try engine.start()
    PhoneLineUnit.setEnabled(noiseEnabled, on: phoneLine)
    player.play()
  }

  private func receive(_ message: [String: Any]) throws {
    let type = message["type"] as? String
    if type == "pong" {
      guard pongsPending > 0 else { return }
      pongsPending -= 1
      if pongsPending == 0 { receiptBarrier?.finish() }
      return
    }
    guard active else { return }
    let id = message["turn_id"] as? String ?? ""
    switch type {
    case "caption":
      if let speaker = message["speaker"] as? String, let text = message["text"] as? String,
        !id.isEmpty
      {
        caption(id, speaker, text, message["start_ms"] as? Int)
      }
    case "audio":
      guard !stopped.contains(id) else { return }
      guard !id.isEmpty, let text = message["pcm"] as? String, let data = Data(base64Encoded: text),
        data.count > 0, data.count.isMultiple(of: 2),
        let offset = message["offset_samples"] as? Int,
        offset == (items[id]?.queued ?? 0)
      else { throw ClientError(message: "The audio stream lost its place.") }
      let count = data.count / 2
      guard
        let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(count))
      else { throw ClientError(message: "Cannot play patient audio.") }
      buffer.frameLength = buffer.frameCapacity
      data.withUnsafeBytes { bytes in
        let src = bytes.bindMemory(to: Int16.self)
        for i in 0..<count { buffer.floatChannelData![0][i] = Float(src[i]) / 32768 }
      }
      try restoreIdleEngine()
      let start = max(tail, renderSample + 128)
      var item = items[id] ?? Item()
      item.segments.append(Segment(start: start, offset: offset, length: count))
      item.queued += count
      items[id] = item
      tail = start + Int64(count)
      let generation = audioGeneration
      player.scheduleBuffer(
        buffer, at: AVAudioTime(sampleTime: start, atRate: 24_000),
        options: [], completionCallbackType: .dataPlayedBack
      ) { [weak self] _ in
        Task { @MainActor in
          guard let self, self.active, self.audioGeneration == generation, self.items[id] != nil
          else { return }
          let played = max(self.items[id]?.played ?? 0, offset + count)
          self.items[id]?.played = played
          self.acknowledge(id)
        }
      }
    case "audio_end":
      guard !stopped.contains(id) else { return }
      guard let total = message["samples"] as? Int, let item = items[id], total == item.queued
      else {
        throw ClientError(message: "The patient audio was incomplete.")
      }
      items[id]?.end = total
      acknowledge(id)
    case "stop":
      if items[id] != nil {
        cutoff()
      } else if !stopped.contains(id) {
        stopped.insert(id)
        send(["type": "cutoff", "turn_id": id, "samples": 0])
      }
    case "state":
      let state = message["state"] as? String
      if state == "objectives_completed" {
        close()
        objectivesCompleted()
        return
      }
      lost(state == "interrupted" || state == "ended" ? .callEnded : .connectionLost)
    default: throw ClientError(message: "Unsupported voice message.")
    }
  }
  private var renderSample: Int64 {
    guard let time = player.lastRenderTime, let current = player.playerTime(forNodeTime: time)
    else { return 0 }
    return current.sampleTime
  }
  private func acknowledge(_ id: String) {
    guard let item = items[id], let total = item.end, item.played == total else { return }
    items.removeValue(forKey: id)
    stopped.insert(id)
    send(["type": "played", "turn_id": id, "samples": total])
  }
  private func cutoff(resume: Bool = true) {
    let cursor = renderSample - Int64(player.outputPresentationLatency * 24_000)
    let pending = items
    items.removeAll()
    audioGeneration += 1
    if resume {
      player.stop()
      if engine.isRunning { player.play() }
    }
    tail = 0
    output.reset()
    for (id, item) in pending {
      let samples = item.segments.reduce(item.played) { already, segment in
        guard cursor >= segment.start else { return already }
        return max(already, segment.offset + min(segment.length, Int(cursor - segment.start)))
      }
      stopped.insert(id)
      send(["type": "cutoff", "turn_id": id, "samples": samples])
    }
  }
  func silence() {
    if ownsAudioSession {
      if outputTap { engine.mainMixerNode.outputVolume = 0 }
      if inputTap { engine.inputNode.isVoiceProcessingInputMuted = true }
    }
    if active && !items.isEmpty { cutoff(resume: false) }
    active = false
    capture?.cancel()
    heartbeat?.cancel()
    if let routeObserver { NotificationCenter.default.removeObserver(routeObserver); self.routeObserver = nil }
    if let configurationObserver { NotificationCenter.default.removeObserver(configurationObserver); self.configurationObserver = nil }
    if ownsAudioSession {
      ownsAudioSession = false
      let engine = engine, player = player, inputInstalled = inputTap, outputInstalled = outputTap
      inputTap = false
      outputTap = false
      // Capture is gated and output is silent. Core Audio can block when releasing the I/O graph.
      audioTeardown = Task {
        await withCheckedContinuation { finished in
          Self.teardownQueue.async(qos: .default, flags: .enforceQoS) {
            if inputInstalled { engine.inputNode.removeTap(onBus: 0) }
            if outputInstalled { player.removeTap(onBus: 0) }
            player.stop()
            engine.stop()
            if inputInstalled { engine.inputNode.isVoiceProcessingInputMuted = false }
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
            finished.resume()
          }
        }
      }
    }
    output.reset()
  }
  func stop() async {
    silence()
    if enqueuePing() {
      // The relay replies only after processing the earlier playout and cutoff frames.
      let barrier = AsyncStream<Void>.makeStream()
      receiptBarrier = barrier.continuation
      outgoing?.finish()
      let timeout = Task {
        do { try await Task.sleep(for: .seconds(2)) } catch { return }
        barrier.continuation.finish()
      }
      for await _ in barrier.stream {}
      timeout.cancel()
    }
    close()
  }
  func waitForAudioTeardown() async {
    await audioTeardown?.value
  }
  func close() {
    silence()
    receiptBarrier?.finish()
    receiptBarrier = nil
    outgoing?.finish()
    outgoing = nil
    reader?.cancel()
    writer?.cancel()
    socket?.cancel(with: .goingAway, reason: nil)
    socket = nil
  }
}

/// Detect the onset of sustained near-end speech in echo-cancelled 24 kHz PCM.
private struct SpeechOnset {
  private var floor = 0.003
  private var speechSamples = 0
  private var quietSamples = 0
  private var speaking = false

  mutating func began(in pcm: Data) -> Bool {
    let count = pcm.count / 2
    guard count > 0 else { return false }
    let energy = pcm.withUnsafeBytes { bytes in
      bytes.bindMemory(to: Int16.self).reduce(0.0) { sum, sample in
        let value = Double(sample) / 32768
        return sum + value * value
      }
    }
    let rms = sqrt(energy / Double(count))
    let seconds = Double(count) / 24_000
    let alpha = 1 - exp(-seconds / (rms < floor ? 0.09 : 2.5))
    floor += alpha * (min(rms, 0.035) - floor)
    if rms > max(0.035, floor * 3.5) {
      quietSamples = 0
      speechSamples += count
      if !speaking && speechSamples >= 2880 {
        speaking = true
        return true
      }
    } else {
      quietSamples += count
      speechSamples = 0
      if quietSamples >= 4800 { speaking = false }
    }
    return false
  }
}

private final class MediaOrigin: NSObject, URLSessionTaskDelegate {
  func urlSession(
    _ session: URLSession, task: URLSessionTask,
    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
    completionHandler: @escaping (URLRequest?) -> Void
  ) { completionHandler(nil) }
}
