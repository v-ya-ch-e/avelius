import AVFAudio
import SwiftUI

@MainActor final class Session: ObservableObject {
  @Published var api: API?
  @Published var destination: Destination = .learn
  @Published var path: LearningPath?
  @Published var loaded = false
  @Published var notice = ""
  @Published var busy = false
  @Published var changedBrief = false
  @Published var voice = Voice()
  private var briefVersion = ""
  private var startJob: Task<Void, Never>?
  private var closing = false
  private var sendingEnds = false
  init() { if let account = Vault.load() { api = API(access: account) } }
  func authorize(origin: String, token: String) async throws {
    let account = Access(
      origin: try API.origin(origin), token: token.trimmingCharacters(in: .whitespacesAndNewlines))
    let candidate = API(access: account)
    let response = try await candidate.fetch("learn/path", PathResponse.self)
    try Vault.store(account)
    api = candidate
    path = response.path
    loaded = true
    notice = ""
    destination = .learn
  }
  func signOut() {
    try? Vault.store(nil)
    api = nil
    path = nil
    loaded = false
    notice = ""
    destination = .learn
  }
  func learn() {
    destination = .learn
    notice = ""
    changedBrief = false
  }
  func brief(_ step: LearningStep) {
    briefVersion = path?.versionId ?? ""
    changedBrief = false
    notice = ""
    destination = .brief(step.id)
  }
  func refresh() async throws {
    guard let api else { return }
    let next = try await api.fetch("learn/path", PathResponse.self).path
    try Task.checkCancellation()
    if case .brief(let id) = destination {
      if next?.steps.contains(where: { $0.id == id }) != true {
        learn()
        notice = "This step changed. Choose a case from the updated path."
      } else if next?.versionId != briefVersion {
        changedBrief = true
      }
    }
    path = next
    loaded = true
  }
  func acknowledge() {
    briefVersion = path?.versionId ?? ""
    changedBrief = false
    notice = ""
  }
  func start(
    _ step: LearningStep, parent: Encounter? = nil, moment: Moment? = nil, revision: Int? = nil,
    expectedVersion: String? = nil
  ) {
    guard !busy, !closing, let api else { return }
    let version =
      parent?.version ?? expectedVersion
      ?? (briefVersion.isEmpty ? path?.versionId ?? "" : briefVersion)
    guard parent != nil || (version == path?.versionId && !changedBrief && step.canStart) else {
      changedBrief = true
      return
    }
    busy = true
    notice = ""
    startJob = Task {
      defer {
        busy = false
        startJob = nil
      }
      guard await AVAudioApplication.requestRecordPermission() else {
        notice = "Microphone access is off. Enable it in Settings to start."
        return
      }
      guard !Task.isCancelled else { return }
      let route: String
      let body: [String: Any]
      if let parent, let moment, let revision {
        route = "attempts/" + parent.id + "/replays"
        body = ["moment_id": moment.id, "transcript_revision": revision]
      } else {
        route = "learn/steps/" + step.id + "/attempts"
        body = ["expected_version_id": version]
      }
      let operation =
        "start." + api.storageScope + "." + route + "." + version + "." + (moment?.id ?? "") + "."
        + String(revision ?? 0)
      let key = UserDefaults.standard.string(forKey: operation) ?? UUID().uuidString
      UserDefaults.standard.set(key, forKey: operation)
      do {
        let record = try await api.fetch(route, Attempt.self, method: "POST", body: body, key: key)
        UserDefaults.standard.removeObject(forKey: operation)
        let encounter = Encounter(
          id: record.id, version: version, step: step, parent: parent?.id, moment: moment,
          parentRevision: revision)
        if record.phase == "ended" {
          destination = .review(encounter)
          return
        }
        rememberEnd(record.id, reason: "interrupted", api: api)
        voice = Voice()
        destination = .call(encounter)
        do { try await voice.connect(api: api, encounter: encounter) } catch {
          if !Task.isCancelled {
            voice.silence()
            voice.interrupted = true
            voice.message = error.localizedDescription
          }
        }
      } catch {
        notice = error.localizedDescription
        if let issue = error as? ClientError, (400..<500).contains(issue.status),
          issue.status != 429
        {
          UserDefaults.standard.removeObject(forKey: operation)
        }
        if (error as? ClientError)?.code == "version_changed" {
          try? await refresh()
          changedBrief = true
        }
      }
    }
  }
  func retryConnection(_ encounter: Encounter) {
    guard let api, !busy, !closing else { return }
    busy = true
    startJob = Task {
      defer {
        busy = false
        startJob = nil
      }
      let previous = voice
      await previous.stop()
      guard !Task.isCancelled else { return }
      voice = Voice()
      do { try await voice.connect(api: api, encounter: encounter, continuing: previous) } catch {
        if !Task.isCancelled {
          voice.silence()
          voice.interrupted = true
          voice.message = error.localizedDescription
        }
      }
    }
  }
  func finish(_ encounter: Encounter, interrupted: Bool = false) {
    guard let api, !closing else { return }
    closing = true
    startJob?.cancel()
    let active = voice
    active.silence()
    rememberEnd(encounter.id, reason: interrupted ? "interrupted" : "ended_by_student", api: api)
    destination =
      (encounter.isReplay
        || (!encounter.step.isExam && encounter.step.completionView == "completion" && !interrupted))
      ? .complete(encounter) : .review(encounter)
    Task {
      async let shutdown: Void = active.stop()
      // Allow the connected receipt to reach the server before a very short call ends.
      try? await Task.sleep(for: .milliseconds(250))
      await flushEnds()
      await shutdown
      closing = false
    }
  }
  private func rememberEnd(_ id: String, reason: String, api: API) {
    let key = "end." + api.storageScope
    var commands = UserDefaults.standard.dictionary(forKey: key) as? [String: String] ?? [:]
    commands[id] = reason
    UserDefaults.standard.set(commands, forKey: key)
  }
  func flushEnds() async {
    guard let api, !sendingEnds else { return }
    sendingEnds = true
    defer { sendingEnds = false }
    let key = "end." + api.storageScope
    let commands = UserDefaults.standard.dictionary(forKey: key) as? [String: String] ?? [:]
    for (id, reason) in commands {
      if case .call(let active) = destination, active.id == id { continue }
      do {
        try await api.data("attempts/" + id + "/end", method: "POST", body: ["reason": reason])
      } catch { if (error as? ClientError)?.status != 404 { continue } }
      var current = UserDefaults.standard.dictionary(forKey: key) as? [String: String] ?? [:]
      current.removeValue(forKey: id)
      UserDefaults.standard.set(current, forKey: key)
    }
  }
  func original(_ replay: Encounter) {
    guard let id = replay.parent else {
      learn()
      return
    }
    destination = .review(Encounter(id: id, version: replay.version, step: replay.step))
  }
}

@MainActor func pollVisible(
  _ update: @escaping @MainActor () async throws -> Void,
  failed: @escaping @MainActor (Error) -> Void
) async {
  var delay = 1
  while !Task.isCancelled {
    let tick = ContinuousClock.now
    do {
      try await update()
      delay = 1
    } catch {
      if Task.isCancelled { return }
      failed(error)
      delay = min(8, delay * 2)
    }
    do { try await ContinuousClock().sleep(until: tick.advanced(by: .seconds(delay))) } catch {
      return
    }
  }
}
