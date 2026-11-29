import AVFAudio
import SwiftUI

enum LearnerAccountState: Equatable {
  case signedOut, restoring, restoreFailed(String), expired, legacy
  case signedIn(LearnerAccount)
}

@MainActor final class Session: ObservableObject {
  @Published private(set) var api: API
  @Published private(set) var accountState: LearnerAccountState
  @Published private(set) var courseChoices: [CourseChoice] = []
  @Published private(set) var courseCatalogLoaded = false
  @Published var destination: Destination = .learn
  @Published var course: Course?
  var showingPreview: Bool { accountState == .signedOut || accountState == .expired }
  var selectedCourseID: String? { api.pathID }
  var selectedCourseTitle: String? {
    course?.title ?? courseChoices.first { $0.id == selectedCourseID }?.title
  }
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
  private var drainingEnd: String?
  private var sendingEnds = false
  private var restoreJob: Task<Void, Never>?
  private var restoring: Bool { restoreJob != nil }
  private var restoringCredentials: LearnerCredentials?
  private var changingAccount = false
  private var identityGeneration = UUID()
  private var catalogueRequest = 0
  private var appliedCatalogueRequest = 0
  private var invitePreview: (code: String, choice: CourseChoice)?
  private var interruptedReview: (subject: String, courseID: String, encounter: Encounter)?
  private let refreshStore: LearnerRefreshStore
  private let defaults: UserDefaults
  private var previewCalls: [Encounter]
  private static let previewKey = API.localStorageKey("preview.calls." + OfflinePreview.versionId)
  private static let nativeAccountKey = API.localStorageKey("learner.account.used")

  init(
    api: API = API(access: LearnerAccess.load()), defaults: UserDefaults = .standard,
    refreshStore: LearnerRefreshStore = .keychain
  ) {
    self.api = api
    self.defaults = defaults
    self.refreshStore = refreshStore
    do {
      if try refreshStore.load() != nil {
        self.api = api.withAccess(nil)
        accountState = .restoring
      } else if api.access != nil && !defaults.bool(forKey: Self.nativeAccountKey) {
        accountState = .legacy
      } else {
        self.api = api.withAccess(nil)
        accountState = .signedOut
      }
    } catch {
      self.api = api.withAccess(nil)
      accountState = .restoreFailed(error.localizedDescription)
    }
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
    let scope = encounter.isPreview ? api.withAccess(nil).storageScope : api.storageScope
    return "timeline." + scope + "." + encounter.version + "." + encounter.id + "."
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
    guard api.pathID != nil, accountState != .expired else { return false }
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
    let generation = identityGeneration
    guard source.pathID != nil else { return }
    let next: Course?
    do { next = try await source.publishedCourse() } catch {
      guard !Task.isCancelled, isCurrent(source, generation: generation) else { return }
      if (error as? ClientError)?.code == ClientError.expiredSession.code {
        expireAccount()
      } else if source.access != nil, let failure = error as? ClientError,
        [401, 403].contains(failure.status)
      {
        course = nil
        loaded = true
        if case .brief = destination { learn() }
        throw ClientError(message: "Update the live credential in your learner account.", status: failure.status)
      }
      throw error
    }
    guard isCurrent(source, generation: generation) else { return }
    try Task.checkCancellation()
    if next == nil, source.credentials != nil, course != nil {
      try await loadCurrentAccountCourse()
      return
    }
    applyCourse(next)
  }
  private func isCurrent(_ source: API, generation: UUID, compareCourse: Bool = true) -> Bool {
    identityGeneration == generation && source.isSameAccount(as: api)
      && (!compareCourse || source.pathID == api.pathID)
  }
  private func applyCourse(_ next: Course?, fromPreview: Bool = false) {
    let previous = course
    if previous != next { course = next }
    if let next, let index = courseChoices.firstIndex(where: { $0.id == selectedCourseID }),
      courseChoices[index].publicationId != next.versionId || courseChoices[index].title != next.title
    {
      courseChoices[index] = CourseChoice(
        pathId: courseChoices[index].id, title: next.title, publicationId: next.versionId, enrolled: true)
    }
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
  func restoreLearner() async {
    if let restoreJob {
      await restoreJob.value
      return
    }
    guard !Task.isCancelled, !changingAccount, accountState != .expired else { return }
    // Foreground views can cancel their wait without cancelling the account restore.
    let job = Task {
      defer { restoreJob = nil }
      await performLearnerRestore()
    }
    restoreJob = job
    await job.value
  }

  private func performLearnerRestore() async {
    let generation = identityGeneration
    do {
      if let credentials = api.credentials {
        let learner = try await credentials.authorizedSession()
        guard identityGeneration == generation, accountState != .expired else { return }
        accountState = .signedIn(learner.account)
      } else {
        guard accountState != .legacy else { return }
        guard let stored = try refreshStore.load() else {
          if !showingPreview { resetToPreview() }
          return
        }
        accountState = .restoring
        let credentials = restoringCredentials
          ?? LearnerCredentials(api: api.withAccess(nil), store: refreshStore, credential: stored)
        restoringCredentials = credentials
        let learner = try await credentials.authorizedSession()
        guard identityGeneration == generation, accountState != .expired else { return }
        restoringCredentials = nil
        activateLearner(learner.account, credentials: credentials)
      }
    } catch {
      guard identityGeneration == generation, accountState != .expired else { return }
      if (error as? ClientError)?.code == ClientError.expiredSession.code {
        expireAccount()
      } else if api.credentials == nil {
        accountState = .restoreFailed(error.localizedDescription)
      } else {
        courseError = error.localizedDescription
      }
      return
    }
    if shouldRefreshPath || api.pathID == nil { await loadInitialAccountCourse() }
  }

  func registerLearner(name: String, email: String, password: String) async throws {
    try await authenticateLearner(email: email, password: password, name: name)
  }

  func signInLearner(email: String, password: String) async throws {
    try await authenticateLearner(email: email, password: password)
  }

  private func authenticateLearner(email: String, password: String, name: String? = nil) async throws {
    guard !changingAccount, !restoring, !busy, !closing, !switchingCourse else {
      throw ClientError(message: "Finish the current operation and try again.")
    }
    if case .signedIn = accountState {
      throw ClientError(message: "Sign out before signing in to another account.")
    }
    if case .call = destination {
      throw ClientError(message: "Finish the call before signing in.")
    }
    changingAccount = true
    defer { changingAccount = false }
    let transport = api.withAccess(nil)
    let learner = try await transport.signInLearner(email: email, password: password, displayName: name)
    try Task.checkCancellation()
    if let old = api.credentials ?? restoringCredentials { _ = try await old.close() }
    restoringCredentials = nil
    let stored = LearnerRefreshCredential(token: learner.refreshToken)
    try refreshStore.save(stored)
    let credentials = LearnerCredentials(api: transport, store: refreshStore, credential: stored, session: learner)
    activateLearner(learner.account, credentials: credentials)
    await loadInitialAccountCourse()
  }

  private func activateLearner(_ account: LearnerAccount, credentials: LearnerCredentials) {
    let previous = api
    let next = api.withAccount(account, credentials: credentials)
    if previous.subject == account.subject, let legacyIDs = previous.access?.courseIDs {
      recoverLegacyEnds(from: legacyIDs, for: next)
    }
    if interruptedReview?.subject != account.subject { interruptedReview = nil }
    defaults.set(true, forKey: Self.nativeAccountKey)
    try? LearnerAccess.save(nil)
    identityGeneration = UUID()
    api = next
    accountState = .signedIn(account)
    courseChoices = []
    courseCatalogLoaded = false
    loaded = false
    if case .call(let encounter) = destination, encounter.isPreview { return }
    if case .review(let encounter) = destination, encounter.isPreview { return }
    course = nil
    learn()
  }

  func signOutLearner() async throws {
    guard !changingAccount, !restoring, !busy, !closing, !switchingCourse else {
      throw ClientError(message: "Finish the current operation before signing out.")
    }
    if case .call = destination {
      throw ClientError(message: "Finish the call before signing out.")
    }
    if accountState == .legacy {
      try disconnectLearner()
      return
    }
    changingAccount = true
    defer { changingAccount = false }
    let source = api
    let revocation: LearnerCredentials.Revocation?
    if let credentials = source.credentials ?? restoringCredentials {
      revocation = try await credentials.close()
    } else if let stored = try refreshStore.load() {
      try refreshStore.save(nil)
      revocation = LearnerCredentials.Revocation(previous: stored, rotation: nil)
    } else {
      revocation = nil
    }
    clearPrivatePreferences(for: source)
    resetToPreview()
    if let revocation {
      do { try await source.revokeLearner(revocation) }
      catch {
        throw ClientError(message: "Signed out on this device. The server could not confirm sign-out.")
      }
    }
  }

  private func resetToPreview() {
    identityGeneration = UUID()
    api = api.withAccess(nil)
    accountState = .signedOut
    courseChoices = []
    courseCatalogLoaded = false
    course = previewCourse()
    courseError = ""
    restoringCredentials = nil
    invitePreview = nil
    interruptedReview = nil
    learn()
    voice = Voice()
  }

  private func expireAccount() {
    guard accountState != .expired else { return }
    if case .review(let encounter) = destination { preserveReview(encounter) }
    accountState = .expired
    course = previewCourse()
    courseChoices = []
    courseCatalogLoaded = false
    courseError = ""
    if case .brief = destination { learn() }
  }

  private func preserveReview(_ encounter: Encounter) {
    if !encounter.isPreview, let subject = api.subject, let courseID = api.pathID {
      interruptedReview = (subject, courseID, encounter)
    }
  }

  func resolveInvite(code: String) async throws -> CourseChoice {
    let source = api
    let generation = identityGeneration
    let resolver = accountState == .expired ? source.withAccess(nil) : source
    let choice = try await resolver.resolveInvite(code: code)
    guard isCurrent(source, generation: generation, compareCourse: false) else { throw CancellationError() }
    invitePreview = (code, choice)
    return choice
  }

  func enroll(code: String) async throws -> CourseChoice {
    guard case .signedIn = accountState else { throw ClientError(message: "Sign in to enroll in this course.") }
    let openingPages = pages
    let source = api
    let generation = identityGeneration
    let expectedID: String
    if let invitePreview, invitePreview.code == code {
      expectedID = invitePreview.choice.id
    } else {
      expectedID = try await resolveInvite(code: code).id
    }
    let choice: CourseChoice
    do { choice = try await source.enroll(code: code) } catch {
      let failure = error
      guard !Task.isCancelled, isCurrent(source, generation: generation, compareCourse: false),
        let catalogue = try? await loadCourseChoices(),
        let enrolled = catalogue.first(where: { $0.id == expectedID }) else { throw failure }
      choice = enrolled
    }
    guard !Task.isCancelled, isCurrent(source, generation: generation, compareCourse: false) else {
      throw CancellationError()
    }
    guard choice.id == expectedID else { throw ClientError(message: "The course enrollment could not be verified.") }
    catalogueRequest += 1
    appliedCatalogueRequest = catalogueRequest
    courseChoices = (courseChoices.filter { $0.id != choice.id } + [choice]).sorted(by: API.courseOrder)
    guard pages == openingPages, !busy, !closing, !switchingCourse, !changingAccount else {
      throw ClientError(message: "You joined this course. Open it from Learn when ready.")
    }
    if case .call = destination {
      throw ClientError(message: "You joined this course. Open it from Learn after the call.")
    }
    let candidate = source.selectingCourse(choice.id)
    let changedCourse = api.pathID != choice.id
    saveCourseSelection(candidate)
    api = candidate
    learn()
    if changedCourse || course == nil {
      applyCourse(nil)
      // The visible-screen poll loads publication and progress after the sheet closes.
      loaded = choice.publicationId == nil
    }
    return choice
  }

  func loadCourseChoices() async throws -> [CourseChoice] {
    catalogueRequest += 1
    let request = catalogueRequest
    let source = api
    let generation = identityGeneration
    do {
      let choices = try await source.courseCatalogue()
      try Task.checkCancellation()
      guard isCurrent(source, generation: generation, compareCourse: false) else { throw CancellationError() }
      guard request > appliedCatalogueRequest else { return courseChoices }
      appliedCatalogueRequest = request
      courseChoices = choices
      courseCatalogLoaded = true
      return choices
    } catch {
      if !Task.isCancelled, isCurrent(source, generation: generation, compareCourse: false),
        (error as? ClientError)?.code == ClientError.expiredSession.code
      { expireAccount() }
      throw error
    }
  }

  private func loadInitialAccountCourse() async {
    let source = api
    let generation = identityGeneration
    do { try await loadCurrentAccountCourse() }
    catch {
      if !Task.isCancelled, isCurrent(source, generation: generation, compareCourse: false), accountState != .expired {
        courseError = error.localizedDescription
      }
    }
  }

  private func loadCurrentAccountCourse() async throws {
    let source = api
    let generation = identityGeneration
    let catalogue = try await loadCourseChoices()
    guard isCurrent(source, generation: generation), !switchingCourse else { return }
    let preferred = source.pathID ?? defaults.string(forKey: coursePreferenceKey(source))
    let choice = catalogue.first { $0.id == preferred }
      ?? catalogue.first { $0.publicationId != nil }
      ?? catalogue.first
    let candidate = source.selectingCourse(choice?.id)
    if source.pathID == choice?.id, course != nil, let choice, choice.publicationId == course?.versionId { return }
    let next = try await candidate.publishedCourse()
    try Task.checkCancellation()
    guard isCurrent(source, generation: generation), !switchingCourse else { return }
    saveCourseSelection(candidate)
    if source.pathID != candidate.pathID, case .brief = destination { learn() }
    api = candidate
    applyCourse(next)
    if let interruptedReview, let id = candidate.pathID, interruptedReview.courseID == id,
      interruptedReview.subject == candidate.subject
    {
      destination = .review(interruptedReview.encounter)
      self.interruptedReview = nil
    }
  }

  private func coursePreferenceKey(_ source: API) -> String { "course." + source.accountStorageScope }

  private func saveCourseSelection(_ source: API) {
    defaults.set(source.pathID, forKey: coursePreferenceKey(source))
    guard let id = source.pathID else { return }
    let key = "known-courses." + source.accountStorageScope
    var known = defaults.stringArray(forKey: key) ?? []
    if !known.contains(id) {
      known.append(id)
      defaults.set(known, forKey: key)
    }
  }

  private func clearPrivatePreferences(for source: API) {
    guard source.subject != nil else { return }
    let knownKey = "known-courses." + source.accountStorageScope
    var ids = Set(defaults.stringArray(forKey: knownKey) ?? [])
    ids.formUnion(source.access?.courseIDs ?? [])
    if let id = source.pathID { ids.insert(id) }
    let scopes = ids.map { source.storageScope(for: $0) }
    for key in defaults.dictionaryRepresentation().keys where scopes.contains(where: {
      key.hasPrefix("timeline." + $0 + ".") || key.hasPrefix("start." + $0 + ".")
    }) {
      defaults.removeObject(forKey: key)
    }
    defaults.removeObject(forKey: knownKey)
    defaults.removeObject(forKey: coursePreferenceKey(source))
  }

  func connectLearner(token: String) async throws {
    guard accountState == .signedOut || accountState == .legacy, !changingAccount, !restoring else {
      throw ClientError(message: "Sign out before using a team-issued credential.")
    }
    changingAccount = true
    defer { changingAccount = false }
    var access = try LearnerAccess(token: token)
    if let current = api.access, current.subject == access.subject,
      let retained = access.selectingCourse(current.pathID)
    {
      access = retained
    }
    var candidate = api.withAccess(access)
    var next = try await candidate.publishedCourse()
    if next == nil, access.courseIDs.count > 1,
      let firstPublished = try await candidate.courseCatalogue().first,
      let available = access.selectingCourse(firstPublished.id)
    {
      access = available
      candidate = api.withAccess(access)
      next = try await candidate.publishedCourse()
    }
    try Task.checkCancellation()
    try LearnerAccess.save(access)
    let fromPreview = showingPreview
    let changedOwner = api.subject != candidate.subject && !fromPreview
    if changedOwner { learn() }
    defaults.removeObject(forKey: Self.nativeAccountKey)
    identityGeneration = UUID()
    api = candidate
    accountState = .legacy
    courseChoices = []
    courseCatalogLoaded = false
    applyCourse(next, fromPreview: fromPreview)
    notice = ""
  }

  func selectCourse(_ id: String) async throws {
    guard !busy, !closing, !switchingCourse, !changingAccount, accountState != .expired else {
      throw ClientError(message: "The course is unavailable. Try again from Learn.")
    }
    if case .call = destination { throw ClientError(message: "Finish the call before opening another course.") }
    let source = api
    let generation = identityGeneration
    let openingPages = pages
    if id == source.pathID {
      learn()
      return
    }
    switchingCourse = true
    defer { switchingCourse = false }
    let candidate: API
    if source.credentials != nil {
      let choices = courseChoices.contains(where: { $0.id == id }) ? courseChoices : try await loadCourseChoices()
      guard choices.contains(where: { $0.id == id && $0.enrolled }), isCurrent(source, generation: generation) else {
        throw ClientError(message: "This course is unavailable.")
      }
      candidate = source.selectingCourse(id)
    } else if let access = source.access?.selectingCourse(id) {
      candidate = source.withAccess(access)
    } else {
      throw ClientError(message: "This course is unavailable.")
    }
    let next = try await candidate.publishedCourse()
    if next == nil && candidate.credentials != nil {
      let choices = try await loadCourseChoices()
      guard choices.contains(where: { $0.id == id }) else {
        throw ClientError(message: "This course is unavailable.")
      }
    }
    try Task.checkCancellation()
    guard pages == openingPages, !busy, !closing, isCurrent(source, generation: generation) else {
      throw ClientError(message: "The course could not be changed. Try again from Learn.")
    }
    if let access = candidate.access {
      guard next != nil else { throw ClientError(message: "This course is waiting for publication.") }
      try LearnerAccess.save(access)
    } else {
      saveCourseSelection(candidate)
    }
    api = candidate
    learn()
    applyCourse(next)
  }

  func disconnectLearner() throws {
    guard accountState == .legacy else { return }
    let source = api
    try LearnerAccess.save(nil)
    recoverLegacyEnds(from: source.access?.courseIDs ?? [], for: source)
    clearPrivatePreferences(for: source)
    resetToPreview()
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
    guard !busy, !closing, !switchingCourse, !changingAccount,
      accountState != .expired || parent?.isPreview != false else { return }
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
    let generation = identityGeneration
    guard let pathID = source.pathID else { return }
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
      guard !Task.isCancelled, !dismissedStart, isCurrent(source, generation: generation) else { return }
      let route: String
      let body: [String: Any]
      if let parent, let moment, let revision {
        route = "attempts/" + parent.id + "/replays"
        body = ["moment_id": moment.id, "expected_revision": revision]
      } else {
        route = "attempts"
        body = ["path_id": pathID, "step_id": step.id, "expected_publication_id": version]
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
        if dismissedStart || !isCurrent(source, generation: generation) {
          if record.phase != "ended" {
            setPendingEnd(record.id, reason: "interrupted", source: source)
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
        setPendingEnd(record.id, reason: "interrupted")
        voice = Voice()
        destination = .call(encounter)
        await voice.connect(api: source, encounter: encounter)
      } catch {
        guard isCurrent(source, generation: generation) else { return }
        if (error as? ClientError)?.code == ClientError.expiredSession.code { expireAccount() }
        if !dismissedStart { notice = error.localizedDescription }
        if let issue = error as? ClientError, (400..<500).contains(issue.status),
          issue.status != 401, issue.status != 429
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
  func pauseCall(_ encounter: Encounter, inBackground: Bool = false) {
    guard !encounter.isPreview, case .call(let current) = destination, current.id == encounter.id else { return }
    startJob?.cancel()
    voice.pause(inBackground: inBackground)
  }

  func retryConnection(_ encounter: Encounter) {
    guard !encounter.isPreview, !busy, !closing, accountState != .expired,
      case .call(let current) = destination, current.id == encounter.id else { return }
    busy = true
    startJob = Task {
      defer {
        busy = false
        startJob = nil
      }
      let previous = voice
      await previous.stop()
      await previous.waitForAudioTeardown()
      guard !Task.isCancelled else { return }
      voice = Voice()
      await voice.connect(api: api, encounter: encounter, continuing: previous)
    }
  }
  func recoverCompletedPractice(_ encounter: Encounter) async {
    let source = api
    let generation = identityGeneration
    guard let result = try? await source.fetch("attempts/" + encounter.id, AttemptDetail.self),
      !Task.isCancelled, isCurrent(source, generation: generation), result.attempt.completedObjectives
    else { return }
    finish(encounter, completedByServer: true)
  }

  func finish(_ encounter: Encounter, interrupted: Bool = false, completedByServer: Bool = false) {
    guard !closing, case .call(let current) = destination, current.id == encounter.id,
      !completedByServer || encounter.supportsLiveProgress
    else { return }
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
    drainingEnd = encounter.id
    startJob?.cancel()
    let active = voice
    active.silence()
    setPendingEnd(encounter.id, reason: completedByServer ? nil : interrupted ? "interrupted" : "ended_by_student")
    if accountState == .expired { preserveReview(encounter) }
    destination = .review(encounter)
    Task {
      await active.stop()
      drainingEnd = nil
      if !completedByServer { await flushEnds() }
      await active.waitForAudioTeardown()
      closing = false
    }
  }
  private func setPendingEnd(_ id: String, reason: String?, source: API? = nil) {
    let owner = source ?? api
    guard owner.subject != nil else { return }
    let key = "end." + owner.accountStorageScope
    var commands = defaults.dictionary(forKey: key) as? [String: String] ?? [:]
    commands[id] = reason
    defaults.set(commands, forKey: key)
  }
  func flushEnds() async {
    guard api.subject != nil, !sendingEnds else { return }
    sendingEnds = true
    defer { sendingEnds = false }
    let client = api
    let generation = identityGeneration
    if await client.credentials?.expired == true {
      if isCurrent(client, generation: generation, compareCourse: false) { expireAccount() }
      return
    }
    guard isCurrent(client, generation: generation, compareCourse: false) else { return }
    let previousIDs = client.access?.courseIDs ?? courseChoices.map(\.id)
    recoverLegacyEnds(from: previousIDs, for: client)
    await flushEnds(using: client, generation: generation, key: "end." + client.accountStorageScope)
  }

  private func recoverLegacyEnds(from ids: [String], for client: API) {
    let key = "end." + client.accountStorageScope
    var commands = defaults.dictionary(forKey: key) as? [String: String] ?? [:]
    for id in ids {
      let oldKey = "end." + client.storageScope(for: id)
      guard let old = defaults.dictionary(forKey: oldKey) as? [String: String] else { continue }
      commands.merge(old) { current, _ in current }
      defaults.set(commands, forKey: key)
      defaults.removeObject(forKey: oldKey)
    }
  }
  private func flushEnds(using client: API, generation: UUID, key: String) async {
    let commands = defaults.dictionary(forKey: key) as? [String: String] ?? [:]
    for id in commands.keys {
      guard isCurrent(client, generation: generation, compareCourse: false) else { return }
      if drainingEnd == id { continue }
      if case .call(let active) = destination, active.id == id { continue }
      guard let reason = (defaults.dictionary(forKey: key) as? [String: String])?[id] else { continue }
      do {
        try await client.data("attempts/" + id + "/end", method: "POST", body: ["reason": reason], retryAfterRefresh: true)
      } catch {
        if (error as? ClientError)?.code == ClientError.expiredSession.code {
          if isCurrent(client, generation: generation, compareCourse: false) { expireAccount() }
          return
        }
        if (error as? ClientError)?.status != 404 { continue }
      }
      var current = defaults.dictionary(forKey: key) as? [String: String] ?? [:]
      guard current[id] == reason else { continue }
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
