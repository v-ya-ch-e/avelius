import AVFoundation
import Combine
import ElevenLabs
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
  var revision: Int
}
@MainActor final class Voice: ObservableObject {
  private var relay: LiveMedia?
  private let client = ConversationClient()
  private let noise = LineNoise()
  private let meter = PatientAudioMeter()
  let output = PatientOutput()
  private var subscriptions = Set<AnyCancellable>()
  private var api: API?
  private var attempt = ""
  private var start = Date()
  private var queue = [[String: Any]]()
  private var sender: Task<Void, Never>?
  private var heartbeat: Task<Void, Never>?
  private var interruptedKeys = Set<String>()
  private var accepting = false
  private var connected = false
  @Published var captions: [Caption] = []
  @Published var interrupted = false
  @Published var muted = false
  @Published var message = ""
  @Published var started: Date?
  init() {
    meter.report = { [weak self] decibels, time in
      Task { @MainActor in
        guard let self, self.accepting, !self.interrupted else { return }
        self.output.receive(decibels, at: time)
      }
    }
    client.addAgentAudioObserver(meter)
    client.$chatHistory.sink { [weak self] history in self?.observe(history.compactMap(\.message)) }
      .store(in: &subscriptions)
    client.callbacks.onDisconnect = { [weak self] _ in Task { @MainActor in self?.lostConnection() }
    }
    client.callbacks.onInterruption = { [weak self] _ in
      Task { @MainActor in
        guard let self, self.accepting else { return }
        self.output.reset()
        guard let item = self.captions.last, item.speaker == "patient"
        else { return }
        self.interruptedKeys.insert(item.id)
        self.update(item.id, speaker: item.speaker, text: "", interrupted: true)
      }
    }
    client.callbacks.onAgentResponseCorrection = { [weak self] _, corrected, eventID in
      Task { @MainActor in
        guard let self, self.accepting,
          let item = self.client.chatHistory.compactMap(\.message).last(where: {
            $0.role == .agent && $0.eventId == eventID
          })
        else { return }
        let key = "patient-" + item.id
        self.interruptedKeys.insert(key)
        self.update(key, speaker: "patient", text: corrected, interrupted: true)
      }
    }
  }
  func connect(api: API, encounter: Encounter, continuing previous: Voice? = nil) async throws {
    self.api = api
    attempt = encounter.id
    interrupted = false
    message = ""
    accepting = true
    connected = false
    queue = previous?.queue ?? []
    captions = previous?.captions ?? []
    muted = previous?.muted ?? false
    started = previous?.started
    interruptedKeys = previous?.interruptedKeys ?? []
    let credential = try await api.fetch(
      "attempts/" + attempt + "/join", JoinCredential.self, method: "POST",
      body: api.access == nil ? ["client": "ios"] : nil)
    if credential.transport == "avelius.media.v2" {
      let media = LiveMedia(output: output)
      relay = media
      media.muted = muted
      media.caption = { [weak self] id, speaker, text in
        guard let self, self.accepting else { return }
        if let i = self.captions.firstIndex(where: { $0.id == id }) {
          self.captions[i].text = text
        } else {
          self.captions.append(
            Caption(id: id, speaker: speaker, text: text, start: self.offset, revision: 1))
        }
      }
      media.disconnected = { [weak self] in self?.lostConnection() }
      try await media.connect(credential, attempt: attempt)
      try Task.checkCancellation()
      start = started ?? Date()
      started = start
      connected = true
      return
    }
    guard credential.transport == "webrtc", let token = credential.conversationToken else {
      throw ClientError(message: "This patient needs a live iPhone voice binding.")
    }
    try Task.checkCancellation()
    try await client.setMicMuted(muted)
    client.setAgentMuted(false)
    _ = try await client.startVoiceConversation(.conversationToken(token))
    try Task.checkCancellation()
    guard accepting, !interrupted else { throw ClientError(message: "Connection interrupted.") }
    start = started ?? Date()
    started = start
    connected = true
    queue.insert(event("connected", at: 0, data: [:]), at: 0)
    scheduleSend()
    let target = attempt
    heartbeat = Task { [weak self] in
      while !Task.isCancelled {
        do { try await Task.sleep(for: .seconds(10)) } catch { return }
        guard let self, self.accepting, self.attempt == target else { return }
        self.queue.append(self.event("heartbeat", at: self.offset, data: [:]))
        self.scheduleSend()
      }
    }
  }
  func provisionalTranscript(for attemptID: String) -> [SpokenTurn] {
    guard attemptID == attempt else { return [] }
    return captions.compactMap { caption in
      guard !caption.text.isEmpty else { return nil }
      return SpokenTurn(
        id: caption.id, speaker: caption.speaker, text: caption.text,
        finality: "provisional", delivery: "unverified", startMs: caption.start,
        interrupted: interruptedKeys.contains(caption.id))
    }
  }
  private var offset: Int { max(0, Int(Date().timeIntervalSince(start) * 1000)) }
  private func event(_ type: String, at: Int, data: [String: Any]) -> [String: Any] {
    ["event_id": UUID().uuidString, "type": type, "at_ms": at, "data": data]
  }
  private func observe(_ history: [ElevenLabs.Message]) {
    guard accepting else { return }
    for item in history {
      let speaker = item.role == .user ? "student" : "patient"
      let key = speaker + "-" + item.id
      if interruptedKeys.contains(key) { continue }
      update(key, speaker: speaker, text: item.content, interrupted: false)
    }
  }
  private func update(_ id: String, speaker: String, text: String, interrupted: Bool) {
    let now = connected ? offset : 0
    let idx = captions.firstIndex { $0.id == id }
    if let idx, captions[idx].text == text && !interrupted { return }
    let item = Caption(
      id: id, speaker: speaker, text: text, start: idx.map { captions[$0].start } ?? now,
      revision: idx.map { captions[$0].revision + 1 } ?? 1)
    if let idx { captions[idx] = item } else { captions.append(item) }
    queue.append(
      event(
        "turn_update", at: now,
        data: [
          "source_turn_key": id, "update_no": item.revision, "speaker": speaker,
          "start_ms": item.start, "text": text, "interrupted": interrupted,
        ]))
    scheduleSend()
  }
  private func scheduleSend() {
    guard connected, sender == nil, let api, !queue.isEmpty else { return }
    let route = "attempts/" + attempt + "/events"
    sender = Task { [weak self] in
      guard let self else { return }
      defer { self.sender = nil }
      var delay = 1
      while !self.queue.isEmpty && !Task.isCancelled {
        let batch = Array(self.queue.prefix(128))
        do {
          try await api.data(route, method: "POST", body: ["events": batch])
          try Task.checkCancellation()
          self.queue.removeFirst(batch.count)
          delay = 1
        } catch {
          if Task.isCancelled { return }
          if let problem = error as? ClientError, (400..<500).contains(problem.status),
            problem.status != 429
          {
            self.message = problem.message
            return
          }
          do { try await Task.sleep(for: .seconds(delay)) } catch { return }
          delay = min(8, delay * 2)
        }
      }
    }
  }
  private func lostConnection() {
    guard accepting else { return }
    interrupted = true
    output.reset()
    noise.setEnabled(false)
    heartbeat?.cancel()
  }
  func setNoise(_ enabled: Bool) { noise.setEnabled(enabled && connected && !interrupted) }
  func toggleMute() async {
    if let relay {
      muted.toggle()
      relay.muted = muted
      return
    }
    do {
      try await client.setMicMuted(!muted)
      muted = client.isMicMuted
    } catch { message = "Could not change the microphone. Try again." }
  }
  // Silence locally before doing any remote End or finalization work.
  func silence() {
    accepting = false
    output.reset()
    noise.setEnabled(false)
    if let relay { relay.silence() } else { client.setAgentMuted(true) }
    heartbeat?.cancel()
  }
  func drainEvents() async {
    if let sender {
      await withTaskGroup(of: Void.self) { group in
        group.addTask { await sender.value }
        group.addTask {
          try? await Task.sleep(for: .seconds(1))
          sender.cancel()
        }
        await group.next()
        group.cancelAll()
      }
    }
    sender?.cancel()
    sender = nil
  }
  func stop() async {
    silence()
    if let relay {
      await relay.stop()
      connected = false
      return
    }
    async let drain: Void = drainEvents()
    try? await client.setMicMuted(true)
    await client.endConversation()
    await drain
    connected = false
  }
}
