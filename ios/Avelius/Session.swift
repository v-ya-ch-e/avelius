import AVFAudio
import SwiftUI

@MainActor final class Session: ObservableObject {
  @Published private(set) var api: API
  @Published var destination: Destination = .learn
  @Published var course: Course?
  var showingPreview: Bool { api.access == nil }
  @Published var courseError = ""
  @Published var loaded = false
  @Published var notice = ""
  @Published var busy = false
  @Published private(set) var switchingCourse = false
  @Published var changedBrief = false
  @Published var voice = Voice()
  private var briefVersion = ""
  private var startJob: Task<Void, Never>?
  private var dismissedStart = false
  private var closing = false
  private var sendingEnds = false
  private let defaults: UserDefaults
  private var previewCalls: [Encounter]
  private static let previewKey = "preview.calls." + OfflinePreview.versionId

  init(api: API = API(access: LearnerAccess.load()), defaults: UserDefaults = .standard) {
    self.api = api
    self.defaults = defaults
    previewCalls =
      defaults.data(forKey: Self.previewKey).flatMap {
        try? JSONDecoder().decode([Encounter].self, from: $0)
      } ?? []
    // After a process exit the last revealed turn is the last observed activity.
    let unfinished = previewCalls.indices.filter { previewCalls[$0].previewRun?.durationMs == nil }
    for i in unfinished {
      let elapsed = previewCalls[i].previewRun?.offsets.last ?? 0
      previewCalls[i].previewRun?.durationMs = elapsed
      previewCalls[i].previewRun?.interrupted = true
    }
    if !unfinished.isEmpty { savePreviewCalls() }
    if showingPreview { course = previewCourse() }
  }

  private func savePreviewCalls() {
    defaults.set(try? JSONEncoder().encode(previewCalls), forKey: Self.previewKey)
  }

  private func previewCourse() -> Course {
    let originals = previewCalls.filter { !$0.isReplay && $0.previewRun?.durationMs != nil }
    var previousPassed = true
    let steps = OfflinePreview.cases.map { scenario in
      var step = scenario.step
      let calls = originals.filter { $0.step.id == step.id }
      step.latestAttemptId = calls.last?.id
      let completed = calls.contains { scenario.exampleReview(for: $0).passed == true }
      step.canStart = previousPassed
      step.status = completed ? "completed" : previousPassed ? "current" : "locked"
      previousPassed = previousPassed && completed
      return step
    }
    return Course(
      versionId: OfflinePreview.versionId, title: "Conversation skills", steps: steps,
      layout: OfflinePreview.lessons)
  }

  func openLastAttempt(_ step: LearningStep) {
    guard let id = step.latestAttemptId else { return }
    if showingPreview {
      if let call = previewCalls.first(where: { $0.id == id }) { destination = .review(call) }
    } else {
      destination = .review(Encounter(id: id, version: course?.versionId ?? "", step: step))
    }
  }

  func advancePreview(_ encounter: Encounter) {
    guard case .call(let active) = destination, active.id == encounter.id,
      let i = previewCalls.firstIndex(where: { $0.id == active.id }),
      let scenario = OfflinePreview.scenario(for: active.step), var run = active.previewRun,
      run.durationMs == nil,
      scenario.firstLine(for: active) + run.offsets.count < scenario.callTurns(for: active).count
    else { return }
    run.offsets.append(run.elapsed())
    previewCalls[i].previewRun = run
    savePreviewCalls()
    destination = .call(previewCalls[i])
  }

  private func timelineKey(_ encounter: Encounter, revision: Int) -> String {
    "timeline." + api.storageScope + "." + encounter.version + "." + encounter.id + "."
      + String(revision)
  }
  func lastMoment(_ encounter: Encounter, revision: Int) -> String? {
    defaults.string(forKey: timelineKey(encounter, revision: revision))
  }
  func selectMoment(_ id: String, in encounter: Encounter, revision: Int) {
    defaults.set(id, forKey: timelineKey(encounter, revision: revision))
  }
  func replayCount(_ moment: Moment, in encounter: Encounter, revision: Int) -> Int {
    if encounter.isPreview {
      return previewCalls.filter { call in
        call.parent == encounter.id && call.version == encounter.version
          && call.parentRevision == revision
          && call.moment?.id == moment.id && call.previewRun?.durationMs != nil
          && call.previewRun?.interrupted == false
      }.count
    }
    let key = timelineKey(encounter, revision: revision) + ".replays." + moment.id
    return defaults.stringArray(forKey: key)?.count ?? 0
  }
  func recordReplay(_ encounter: Encounter) {
    guard let parent = encounter.parent, let moment = encounter.moment,
      let revision = encounter.parentRevision
    else { return }
    let original = Encounter(id: parent, version: encounter.version, step: encounter.step)
    let key = timelineKey(original, revision: revision) + ".replays." + moment.id
    var children = defaults.stringArray(forKey: key) ?? []
    if !children.contains(encounter.id) {
      children.append(encounter.id)
      defaults.set(children, forKey: key)
    }
  }
  var shouldRefreshPath: Bool {
    guard !showingPreview else { return false }
    switch destination {
    case .learn, .brief: return true
    case .call(let e), .review(let e): return e.isPreview
    }
  }
  var pages: [LearnerPage] {
    switch destination {
    case .learn, .call: return []
    case .brief(let id): return [.brief(id)]
    case .review(let encounter):
      let parent = originalEncounter(for: encounter).map { [LearnerPage.review($0)] } ?? []
      return parent + [.review(encounter)]
    }
  }

  // SwiftUI commits the new path only when the system back gesture completes.
  func pop(to remaining: [LearnerPage]) {
    let current = pages
    guard remaining.count < current.count, current.starts(with: remaining) else { return }
    if busy { dismissedStart = true }
    switch remaining.last {
    case .review(let original): destination = .review(original)
    case .brief(let id): destination = .brief(id)
    case nil: learn()
    }
  }

  func learn() {
    if busy { dismissedStart = true }
    briefVersion = ""
    destination = .learn
    notice = ""
    changedBrief = false
  }
  func brief(_ step: LearningStep) {
    briefVersion = course?.versionId ?? ""
    changedBrief = false
    notice = ""
    destination = .brief(step.id)
  }
  func refresh() async throws {
    let source = api
    guard let access = source.access else { return }
    let next: Course?
    do { next = try await source.publishedCourse() } catch {
      guard !Task.isCancelled, access.token == api.access?.token,
        access.pathID == api.access?.pathID else { return }
      if let failure = error as? ClientError, [401, 403].contains(failure.status) {
        course = nil
        loaded = true
        if case .brief = destination { learn() }
        throw ClientError(message: "Update the live credential in your learner account.", status: failure.status)
      }
      throw error
    }
    guard access.token == api.access?.token, access.pathID == api.access?.pathID
    else { return }
    try Task.checkCancellation()
    applyCourse(next)
  }
  private func applyCourse(_ next: Course?, fromPreview: Bool = false) {
    let previous = course
    if previous != next { course = next }
    courseError = ""
    if case .brief(let id) = destination {
      if let next, let step = next.steps.first(where: { $0.id == id }) {
        if next.versionId != briefVersion || fromPreview {
          changedBrief = true
          destination = .brief(step.id)
        }
      } else if fromPreview,
        let old = previous?.steps.first(where: { $0.id == id }),
        let replacement = publishedMatch(for: old)
      {
        destination = .brief(replacement.id)
        changedBrief = true
      } else {
        learn()
        notice = "The course has changed. Choose a step from the updated course."
      }
    }
    loaded = true
  }
  func connectLearner(token: String) async throws {
    var access = try LearnerAccess(token: token)
    if let current = api.access, current.subject == access.subject,
      let retained = access.selectingCourse(current.pathID)
    {
      access = retained
    }
    var candidate = api.withAccess(access)
    var next = try await candidate.publishedCourse()
    if next == nil, access.courseIDs.count > 1,
      let firstPublished = try await candidate.publishedCourseChoices().first,
      let available = access.selectingCourse(firstPublished.id)
    {
      access = available
      candidate = api.withAccess(access)
      next = try await candidate.publishedCourse()
    }
    try Task.checkCancellation()
    try LearnerAccess.save(access)
    let fromPreview = showingPreview
    api = candidate
    applyCourse(next, fromPreview: fromPreview)
    notice = ""
  }
  func selectCourse(_ id: String) async throws {
    guard case .learn = destination, !busy, !closing, !switchingCourse,
      let current = api.access, id != current.pathID,
      let access = current.selectingCourse(id)
    else { throw ClientError(message: "The course is unavailable. Try again from Learn.") }

    switchingCourse = true
    defer { switchingCourse = false }
    let candidate = api.withAccess(access)
    guard let next = try await candidate.publishedCourse() else {
      throw ClientError(message: "This course is waiting for publication.")
    }
    try Task.checkCancellation()
    guard case .learn = destination, !busy, !closing,
      current.token == api.access?.token, current.pathID == api.access?.pathID else {
      throw ClientError(message: "The course could not be changed. Try again from Learn.")
    }
    try LearnerAccess.save(access)
    api = candidate
    learn()
    applyCourse(next)
  }
  func disconnectLearner() throws {
    try LearnerAccess.save(nil)
    api = api.withAccess(nil)
    course = previewCourse()
    courseError = ""
    learn()
  }
  func publishedMatch(for preview: LearningStep) -> LearningStep? {
    let matches = course?.steps.filter {
      $0.kind == preview.kind && (preview.isExam || $0.patientName == preview.patientName)
    }
    return matches?.count == 1 ? matches?.first : nil
  }
  func acknowledge() {
    briefVersion = course?.versionId ?? ""
    changedBrief = false
    notice = ""
  }
  func start(
    _ step: LearningStep, parent: Encounter? = nil, moment: Moment? = nil, revision: Int? = nil,
    replayCue: String? = nil, expectedVersion: String? = nil
  ) {
    guard !busy, !closing else { return }
    let version =
      parent?.version ?? expectedVersion
      ?? (briefVersion.isEmpty ? course?.versionId ?? "" : briefVersion)
    guard
      parent != nil
        || (version == course?.versionId && !changedBrief && step.canStart
          && course?.steps.contains(where: { $0.id == step.id && $0.canStart }) == true)
    else {
      changedBrief = true
      return
    }
    if parent?.isPreview ?? showingPreview {
      guard let scenario = OfflinePreview.scenario(for: step) else { return }
      if let parent {
        guard !parent.isReplay, !step.isExam, revision == 1, let moment,
          scenario.exampleReview(for: parent).review?.moments.contains(where: { $0.id == moment.id }
          ) == true
        else { return }
        selectMoment(moment.id, in: parent, revision: 1)
      }
      notice = ""
      let call = Encounter(
        id: UUID().uuidString, version: version, step: step,
        parent: parent?.id, moment: moment, parentRevision: revision, replayCue: replayCue, isPreview: true,
        previewRun: PreviewRun(learnerOpens: true))
      previewCalls.append(call)
      savePreviewCalls()
      destination = .call(call)
      return
    }
    let source = api
    guard let access = source.access else { return }
    busy = true
    dismissedStart = false
    notice = ""
    startJob = Task {
      defer {
        busy = false
        startJob = nil
      }
      guard await AVAudioApplication.requestRecordPermission() else {
        if !dismissedStart { notice = "Microphone access is off. Enable it in Settings to start." }
        return
      }
      guard !Task.isCancelled, !dismissedStart, access.token == api.access?.token,
        source.storageScope == api.storageScope else { return }
      let route: String
      let body: [String: Any]
      if let parent, let moment, let revision {
        route = "attempts/" + parent.id + "/replays"
        body = ["moment_id": moment.id, "expected_revision": revision]
      } else {
        route = "attempts"
        body = ["path_id": access.pathID, "step_id": step.id, "expected_publication_id": version]
      }
      let operation =
        "start." + source.storageScope + "." + route + "." + step.id + "." + version + "."
        + (moment?.id ?? "") + "."
        + String(revision ?? 0)
      let key = defaults.string(forKey: operation) ?? UUID().uuidString
      defaults.set(key, forKey: operation)
      do {
        let record = try await source.fetch(route, Attempt.self, method: "POST", body: body, key: key)
        defaults.removeObject(forKey: operation)
        if dismissedStart || access.token != api.access?.token || source.storageScope != api.storageScope {
          if record.phase != "ended" {
            rememberEnd(record.id, reason: "interrupted", scope: source.storageScope)
            await flushEnds()
          }
          return
        }
        let encounter = Encounter(
          id: record.id, version: version, step: step, parent: parent?.id, moment: moment,
          parentRevision: revision, replayCue: replayCue)
        if record.phase == "ended" {
          destination = .review(encounter)
          return
        }
        rememberEnd(record.id, reason: "interrupted")
        voice = Voice()
        destination = .call(encounter)
        await voice.connect(api: source, encounter: encounter)
      } catch {
        if !dismissedStart { notice = error.localizedDescription }
        if let issue = error as? ClientError, (400..<500).contains(issue.status),
          issue.status != 429
        {
          defaults.removeObject(forKey: operation)
        }
        if !dismissedStart, (error as? ClientError)?.status == 409 && parent == nil {
          try? await refresh()
          changedBrief = (error as? ClientError)?.code != "step_locked"
        }
      }
    }
  }
  func retryConnection(_ encounter: Encounter) {
    guard !encounter.isPreview, !busy, !closing else { return }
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
      await voice.connect(api: api, encounter: encounter, continuing: previous)
    }
  }
  func finish(_ encounter: Encounter, interrupted: Bool = false) {
    guard !closing else { return }
    if encounter.isPreview {
      guard let i = previewCalls.firstIndex(where: { $0.id == encounter.id }),
        var run = previewCalls[i].previewRun,
        run.durationMs == nil
      else { return }
      run.durationMs = run.elapsed()
      run.interrupted = interrupted
      previewCalls[i].previewRun = run
      let finished = previewCalls[i]
      savePreviewCalls()
      if showingPreview { course = previewCourse() }
      destination = .review(finished)
      return
    }
    closing = true
    startJob?.cancel()
    let active = voice
    active.silence()
    rememberEnd(encounter.id, reason: interrupted ? "interrupted" : "ended_by_student")
    destination = .review(encounter)
    Task {
      async let shutdown: Void = active.stop()
      // Allow the connected receipt to reach the server before a very short call ends.
      try? await Task.sleep(for: .milliseconds(250))
      await flushEnds()
      await shutdown
      closing = false
    }
  }
  private func rememberEnd(_ id: String, reason: String, scope: String? = nil) {
    let key = "end." + (scope ?? api.storageScope)
    var commands = defaults.dictionary(forKey: key) as? [String: String] ?? [:]
    commands[id] = reason
    defaults.set(commands, forKey: key)
  }
  func flushEnds() async {
    guard let access = api.access, !sendingEnds else { return }
    sendingEnds = true
    defer { sendingEnds = false }
    let client = api
    for id in access.courseIDs {
      await flushEnds(using: client, key: "end." + client.storageScope(for: id))
    }
  }
  private func flushEnds(using client: API, key: String) async {
    let commands = defaults.dictionary(forKey: key) as? [String: String] ?? [:]
    for (id, reason) in commands {
      if case .call(let active) = destination, active.id == id { continue }
      do {
        try await client.data("attempts/" + id + "/end", method: "POST", body: ["reason": reason])
      } catch { if (error as? ClientError)?.status != 404 { continue } }
      var current = defaults.dictionary(forKey: key) as? [String: String] ?? [:]
      current.removeValue(forKey: id)
      defaults.set(current, forKey: key)
    }
  }
  func originalEncounter(for replay: Encounter) -> Encounter? {
    guard let id = replay.parent else { return nil }
    if replay.isPreview, let original = previewCalls.first(where: { $0.id == id }) { return original }
    return Encounter(id: id, version: replay.version, step: replay.step, isPreview: replay.isPreview)
  }

  func original(_ replay: Encounter) {
    guard let original = originalEncounter(for: replay) else {
      learn()
      return
    }
    destination = .review(original)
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
