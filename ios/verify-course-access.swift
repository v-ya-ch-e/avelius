import Foundation

private enum Fixture {
  static let first = "00000000-0000-0000-0000-00000000000a"
  static let second = "00000000-0000-0000-0000-00000000000b"
  static let unpublished = "00000000-0000-0000-0000-00000000000c"
  static let ungranted = "00000000-0000-0000-0000-00000000000d"
  static let publication = "00000000-0000-0000-0000-00000000001b"
  static let step = "00000000-0000-0000-0000-00000000002b"
  static let nextStep = "00000000-0000-0000-0000-00000000002c"
  static let laterStep = "00000000-0000-0000-0000-00000000002d"
  static let firstLesson = "00000000-0000-0000-0000-00000000003b"
  static let laterLesson = "00000000-0000-0000-0000-00000000003c"
  static let token = credential([first.uppercased(), second, first, unpublished])

  static func credential(_ grants: [String]) -> String {
    let claims: [String: Any] = ["role": "learner", "sub": "fixture-learner", "path_ids": grants]
    let payload = try! JSONSerialization.data(withJSONObject: claims).base64EncodedString()
      .replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_")
      .replacingOccurrences(of: "=", with: "")
    return "fixture.\(payload).signature"
  }
}

private final class CourseProtocol: URLProtocol {
  private static let joinLock = NSLock()
  private static var joinRequests = 0
  override class func canInit(with request: URLRequest) -> Bool { true }
  override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
  override func stopLoading() {}

  override func startLoading() {
    let url = request.url!
    precondition(url.scheme == "https" && url.host == AveliusService.host)
    let status: Int
    let body: String
    if request.value(forHTTPHeaderField: "Authorization") != "Bearer " + Fixture.token {
      (status, body) = (401, "{}")
    } else {
      switch url.path {
      case "/v2/paths/" + Fixture.first:
        (status, body) = (200, """
          {"path_id":"\(Fixture.first)","title":"Second alphabetically","publication_id":"fixture-a","steps":[]}
          """)
      case "/v2/paths/" + Fixture.second:
        (status, body) = (200, """
          {"path_id":"\(Fixture.second)","title":"First alphabetically","publication_id":"\(Fixture.publication)",
           "lessons":[{"id":"\(Fixture.firstLesson)","title":"Opening a call","step_ids":["\(Fixture.step)","\(Fixture.nextStep)"]},
                      {"id":"\(Fixture.laterLesson)","title":"Follow-up care","description":"Explain the next steps.",
                       "step_ids":["\(Fixture.laterStep)"]}],
           "steps":[{"step_id":"\(Fixture.step)","mode":"practice","title":"Greeting a patient",
                     "topic":"Opening a call","patient_name":"Sample Patient","portrait_key":"avatar-01-v1",
                     "task":"Say hello","estimated_minutes":2},
                    {"step_id":"\(Fixture.nextStep)","mode":"practice","title":"Asking an open question",
                     "topic":"Opening a call","patient_name":"Sample Patient","portrait_key":"avatar-01-v1",
                     "task":"Ask an open question","estimated_minutes":2},
                    {"step_id":"\(Fixture.laterStep)","mode":"practice","title":"Planning follow-up",
                     "topic":"Follow-up care","patient_name":"Sample Patient","portrait_key":"avatar-01-v1",
                     "task":"Explain follow-up","estimated_minutes":2}]}
          """)
      case "/v2/paths/" + Fixture.second + "/progress":
        precondition(url.query == "publication_id=" + Fixture.publication)
        (status, body) = (200, """
          {"path_id":"\(Fixture.second)","publication_id":"\(Fixture.publication)",
           "steps":[{"step_id":"\(Fixture.step)","completed":true,"can_start":true},
                    {"step_id":"\(Fixture.nextStep)","completed":false,"can_start":true},
                    {"step_id":"\(Fixture.laterStep)","completed":false,"can_start":false}]}
          """)
      case "/v2/paths/" + Fixture.unpublished:
        (status, body) = (404, "{}")
      case "/v2/attempts/" + Fixture.step + "/join":
        precondition(request.httpMethod == "POST" && url.query == "live_progress=true")
        let attempt = Self.joinLock.withLock {
          Self.joinRequests += 1
          return Self.joinRequests
        }
        if attempt == 1 {
          client?.urlProtocol(self, didFailWithError: URLError(.networkConnectionLost))
          return
        }
        (status, body) = attempt == 2
          ? (409, #"{"error":{"code":"resume_pending","message":"Try again shortly."}}"#)
          : (200, """
            {"transport":"avelius.media.v2","ticket":"fictional-ticket","media_path":"/v2/attempts/\(Fixture.step)/media"}
            """)
      case "/v2/attempts/" + Fixture.ungranted + "/join":
        precondition(request.httpMethod == "POST" && url.query == nil)
        (status, body) = (409, #"{"error":{"code":"resume_unavailable","message":"Call ended."}}"#)
      case "/v2/attempts/" + Fixture.step + "/live-progress":
        precondition(request.httpMethod == "GET" && url.query == nil)
        (status, body) = (200, """
          {"revision":4,"objectives":[
            {"id":"\(Fixture.first)","label":"Welcome the patient","status":"partly_demonstrated"},
            {"id":"\(Fixture.second)","label":"Welcome the patient","status":"pending"}]}
          """)
      default:
        preconditionFailure("Unexpected course request: \(url.path)")
      }
    }
    let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: nil, headerFields: nil)!
    client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
    client?.urlProtocol(self, didLoad: Data(body.utf8))
    client?.urlProtocolDidFinishLoading(self)
  }
}

private final class AccountFixture: @unchecked Sendable {
  static let state = AccountFixture()
  static let accountID = "00000000-0000-0000-0000-000000000042"
  static let invitation = "fictional_invitation_code_00000000042"
  private let lock = NSLock()
  private var stored: LearnerRefreshCredential?
  private var operations: [String] = []
  private var catalogueTokens: [String] = []
  private var enrollments = 0
  private var ends = 0

  var store: LearnerRefreshStore {
    LearnerRefreshStore(load: { self.lock.withLock { self.stored } }, save: { value in
      self.lock.withLock { self.stored = value }
    })
  }

  func response(_ request: URLRequest, body: [String: String]) -> (Int, String) {
    lock.withLock {
      precondition(request.url?.scheme == "https" && request.url?.host == AveliusService.host)
      let bearer = request.value(forHTTPHeaderField: "Authorization")
      switch request.url!.path {
      case "/v2/auth/learner/register":
        precondition(bearer == nil && body["display_name"] == "Sam Lane")
        if body["password"] == "fictional rejected password 7" {
          return (422, """
          {"error":{"code":"invalid_fields","message":"Check the submitted fields.",
           "fields":[{"path":"/password","code":"common_password","message":"Choose a less common password."}]}}
          """)
        }
        precondition(body["password"] == "  fictional passphrase 7  ")
        return (200, session(token: "access-expired", refresh: "refresh-initial", expires: "2000-01-01T00:00:00Z"))
      case "/v2/auth/learner/refresh":
        precondition(bearer == nil, "Refresh must not send an access token.")
        let operation = body["operation_id"]!
        let token = body["refresh_token"]!
        precondition(UUID(uuidString: operation) != nil && stored?.operationID == operation && stored?.token == token)
        operations.append(operation)
        if token == "refresh-revoked" { return (401, "{}") }
        if operations.count == 1 { return (503, "{}") }
        if token == "refresh-initial" { return (200, session(token: "access-current", refresh: "refresh-next")) }
        if token == "refresh-next" { return (200, session(token: "access-latest", refresh: "refresh-latest")) }
        precondition(token == "refresh-latest")
        return (200, session(token: "access-end", refresh: "refresh-end"))
      case "/v2/enrollment/invites/resolve":
        precondition(bearer == nil && body["code"] == Self.invitation && request.url?.fragment == nil)
        return (200, choice(id: Fixture.unpublished, publication: "null", enrolled: false))
      case "/v2/learner/courses":
        precondition(bearer == "Bearer access-current" && stored?.token == "refresh-next" && stored?.operationID == nil)
        catalogueTokens.append(bearer!)
        return (200, "{\"courses\":[\(choice(id: Fixture.unpublished, publication: "null", enrolled: true))]}")
      case "/v2/enrollment/enroll":
        precondition(body["code"] == Self.invitation)
        enrollments += 1
        if bearer == "Bearer access-current" { return (401, "{}") }
        precondition(bearer == "Bearer access-latest" && enrollments == 2)
        return (200, choice(id: Fixture.unpublished, publication: "null", enrolled: true))
      case "/v2/attempts/fixture-attempt/end":
        precondition(body["reason"] == "ended_by_student")
        ends += 1
        if bearer == "Bearer access-latest" { return (401, "{}") }
        precondition(bearer == "Bearer access-end" && ends == 2)
        return (200, "{}")
      case "/v2/auth/learner/logout":
        precondition(bearer == nil && body["refresh_token"] == "refresh-end" && stored == nil)
        return (204, "")
      default:
        preconditionFailure("Unexpected account request: \(request.url!.path)")
      }
    }
  }

  func verifyRecoveredRotation() {
    lock.withLock {
      precondition(operations.count == 2 && operations[0] == operations[1])
      precondition(catalogueTokens.count == 2)
    }
  }

  private func session(token: String, refresh: String, expires: String = "2100-01-01T00:00:00.000Z") -> String {
    """
    {"account":{"id":"\(Self.accountID)","subject":"fixture-learner","role":"learner",
     "display_name":"Sam Lane","email":"sam@example.test"},"access_token":"\(token)",
     "access_expires_at":"\(expires)","refresh_token":"\(refresh)"}
    """
  }

  private func choice(id: String, publication: String, enrolled: Bool) -> String {
    """
    {"path_id":"\(id)","title":"Future practice","publication_id":\(publication),"enrolled":\(enrolled)}
    """
  }
}

private final class AccountProtocol: URLProtocol {
  override class func canInit(with request: URLRequest) -> Bool { true }
  override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
  override func stopLoading() {}

  override func startLoading() {
    var data = request.httpBody ?? Data()
    if let stream = request.httpBodyStream {
      stream.open()
      defer { stream.close() }
      var buffer = [UInt8](repeating: 0, count: 512)
      while stream.hasBytesAvailable {
        let count = stream.read(&buffer, maxLength: buffer.count)
        if count <= 0 { break }
        data.append(contentsOf: buffer[..<count])
      }
    }
    let body = (try? JSONDecoder().decode([String: String].self, from: data)) ?? [:]
    let (status, result) = AccountFixture.state.response(request, body: body)
    let response = HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: nil)!
    client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
    client?.urlProtocol(self, didLoad: Data(result.utf8))
    client?.urlProtocolDidFinishLoading(self)
  }
}

@main private struct VerifyCourseAccess {
  static func main() async throws {
    verifyHostStorage()
    verifyRegistrationPasswordRequirements()
    try verifyPortraitAssets()
    verifyCallInterruption()
    verifyCaptionOrdering()
    verifyTranscriptGrouping()
    try verifyPendingCallRecap()
    try await verifyLegacyAccess()
    try await verifyReconnect()
    try await verifyAccountAccess()
    print("Learner course access, session recovery and practice progress checks passed.")
  }

  private static func verifyCaptionOrdering() {
    var captions = [Caption(id: "patient", speaker: "patient", text: "I can do that.", start: 6_000)]
    Caption.receive(Caption(id: "learner", speaker: "student", text: "Would", start: 2_000), in: &captions)
    Caption.receive(Caption(id: "learner", speaker: "student", text: "Would that work?", start: 8_000), in: &captions)
    precondition(captions.map(\.id) == ["learner", "patient"])
    precondition(captions.first?.text == "Would that work?" && captions.first?.start == 2_000)
  }

  private static func verifyTranscriptGrouping() {
    func turn(_ id: String, _ text: String, _ start: Int, speaker: String = "student",
      provisional: Bool = false, interrupted: Bool = false
    ) -> SpokenTurn {
      SpokenTurn(
        id: id, speaker: speaker, text: text, finality: provisional ? "provisional" : "final",
        delivery: speaker == "patient" ? "played" : "captured", startMs: start, interrupted: interrupted)
    }

    let turns = [
      turn("first", "I wanted", 0),
      turn("second", ". to ask about this [click", 5_000),
      turn("patient", "I'm listening.", 6_000, speaker: "patient"),
      turn("patient-more", "Go ahead.", 6_800, speaker: "patient"),
      turn("interrupted", "I was", 7_000, interrupted: true),
      turn("follow-up", "Can you say that again?", 8_000),
      turn("provisional", "Thanks", 9_000, provisional: true),
      turn("next", "Click [details] to see it.", 10_000),
      turn("long-gap", "One more question.", 17_000),
      turn("noise", "[click]", 18_000),
      turn("after-noise", "I got it.", 19_000)
    ]
    let groups = TranscriptGroup.make(from: turns)
    precondition(groups.map(\.id) == [
      "first", "patient", "interrupted", "follow-up", "provisional", "next", "long-gap", "after-noise"
    ])
    let second = groups.first?.fragments.last
    precondition(groups.first?.contains("second") == true && second?.text == "to ask about this")
    precondition(groups.first { $0.id == "patient" }?.contains("patient-more") == true)
    precondition(second?.turn.text == ". to ask about this [click")
    precondition(groups.first { $0.id == "next" }?.fragments.first?.text == "Click [details] to see it.")
    precondition(TranscriptGroup.Fragment(turn("number", ".5 was shown [static]", 0)).text == ".5 was shown")
    if let second, let match = second.emphasis(for: Evidence(turnId: "second", quote: "ask about this")) {
      precondition(second.text[match] == "ask about this")
    } else { preconditionFailure("The exact excerpt must remain highlightable.") }
    precondition(second?.emphasis(for: Evidence(turnId: "first", quote: "ask about this")) == nil)
    precondition(second?.emphasis(for: Evidence(turnId: "second", quote: "this [click")) == nil)
    precondition(TranscriptGroup.make(from: turns, retaining: "noise").contains { $0.contains("noise") })
  }

  private static func verifyPendingCallRecap() throws {
    func detail(status: String, phase: String = "ended", recap: String = "") throws -> AttemptDetail {
      let wire = """
        {"attempt":{"id":"current","patient_name":"Sample Patient","phase":"\(phase)",
         "transcript_status":"partial","review_status":"\(status)","duration_ms":18000,"transcript_revision":7}
         \(recap)}
        """
      return try API.decoder.decode(AttemptDetail.self, from: Data(wire.utf8))
    }

    let summary = "You asked about the patient’s routine."
    let current = #", "recap":{"transcript_revision":7,"summary":"\#(summary)"}"#
    let stale = #", "recap":{"transcript_revision":6,"summary":"Old evidence."}"#
    let preparing = try detail(status: "preparing", recap: current)
    let failed = try detail(status: "failed", recap: current)
    precondition(preparing.pendingRecap(for: "current") == summary)
    precondition(failed.pendingRecap(for: "current") == summary)
    precondition(failed.pendingRecap(for: "other") == nil)
    for unavailable in [try detail(status: "preparing"), try detail(status: "preparing", recap: stale),
      try detail(status: "available", recap: current), try detail(status: "unavailable", recap: current),
      try detail(status: "preparing", phase: "active", recap: current)] {
      precondition(unavailable.pendingRecap(for: "current") == nil)
    }
  }

  private static func verifyRegistrationPasswordRequirements() {
    precondition(!RegistrationPasswordRequirements("orchid7").meetsMinimum)
    precondition(RegistrationPasswordRequirements("orchids7").isValid)
    precondition(!RegistrationPasswordRequirements("orchids²").hasDigit)
    precondition(!RegistrationPasswordRequirements("1234🐈567").hasLetter)
    precondition(!RegistrationPasswordRequirements("e\u{0301}clair7").meetsMinimum)
    precondition(RegistrationPasswordRequirements("e\u{0301}clairs٧").isValid)
    precondition(RegistrationPasswordRequirements("a7" + String(repeating: "🐈", count: 257)).isValid)
  }

  private static func verifyReconnect() async throws {
    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [CourseProtocol.self]
    let api = API(session: URLSession(configuration: config), access: try LearnerAccess(token: Fixture.token))
    let join = try await api.joinCall(Fixture.step, liveProgress: true, reconnecting: true)
    precondition(join.mediaPath == "/v2/attempts/" + Fixture.step + "/media")
    precondition(CallInterruption.audioPaused.canReconnect && CallInterruption.resumePending.canReconnect)
    do {
      _ = try await api.joinCall(Fixture.ungranted, liveProgress: false, reconnecting: true)
      preconditionFailure("The server no longer owns the call.")
    } catch let error as ClientError {
      precondition(error.code == "resume_unavailable" && !CallInterruption.from(error).canReconnect)
    }
  }

  private static func verifyPortraitAssets() throws {
    let files = FileManager.default
    let bundleURL = files.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".bundle")
    defer { try? files.removeItem(at: bundleURL) }
    let contents = bundleURL.appendingPathComponent("Contents")
    let resources = contents.appendingPathComponent("Resources")
    for path in ["portraits/avatar-01-v1.webp", "assets/mara.png", "assets/wordmark.png"] {
      let url = resources.appendingPathComponent(path)
      try files.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
      try Data().write(to: url)
    }
    let info = try PropertyListEncoder().encode(["CFBundleIdentifier": "app.avelius.test.portraits"])
    try info.write(to: contents.appendingPathComponent("Info.plist"))
    let bundle = Bundle(url: bundleURL)!
    precondition(LearnerPortraitAssets.url(for: "avatar-01-v1", in: bundle)?.lastPathComponent == "avatar-01-v1.webp")
    precondition(LearnerPortraitAssets.url(for: "mara-v1", in: bundle)?.lastPathComponent == "mara.png")
    precondition(LearnerPortraitAssets.url(for: "mara", in: bundle)?.lastPathComponent == "mara.png")
    for key in ["initials", "neutral", "wordmark", "avatar-01", "mara-v2", "../assets/mara"] {
      precondition(LearnerPortraitAssets.url(for: key, in: bundle) == nil)
    }
  }

  private static func verifyCallInterruption() {
    let gatewayFailure = CallInterruption.from(ClientError(message: "Request failed (HTTP 502).", status: 502))
    precondition(gatewayFailure.canReconnect && gatewayFailure.message == "The call service is temporarily unavailable.")
    for code in ["resume_unavailable", "call_ended", "session_bound"] {
      let ended = CallInterruption.from(ClientError(message: "Finish this attempt.", status: 409, code: code))
      precondition(!ended.canReconnect && ended.message == CallInterruption.callEnded.message)
    }
    let offline = CallInterruption.from(URLError(.networkConnectionLost))
    precondition(offline.canReconnect && offline.message == CallInterruption.connectionLost.message)
  }

  private static func verifyHostStorage() {
    let expectedHost = CommandLine.arguments.dropFirst().first ?? "doubleu.team"
    precondition(AveliusService.host == expectedHost)
    precondition(API.mediaOrigin.absoluteString == "wss://\(expectedHost)")
    precondition(API().storageScope == "\(expectedHost).v1.demo")
    let suffix = expectedHost == "doubleu.team" ? "" : "." + expectedHost
    precondition(LearnerAccess.keychainService == "app.avelius.learner.live" + suffix)
    precondition(LearnerRefreshStore.keychainService == "app.avelius.learner.account" + suffix)
    precondition(API.localStorageKey("learner.account.used") == "learner.account.used" + suffix)
  }

  private static func verifyLegacyAccess() async throws {
    let access = try LearnerAccess(token: Fixture.token)
    precondition(access.courseIDs == [Fixture.first, Fixture.second, Fixture.unpublished])
    precondition(access.pathID == Fixture.first)
    precondition(access.selectingCourse(Fixture.ungranted) == nil)
    let single = try LearnerAccess(token: Fixture.credential([Fixture.second]))
    precondition(single.pathID == Fixture.second)

    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [CourseProtocol.self]
    let api = API(session: URLSession(configuration: config), access: access)
    let choices = try await api.courseCatalogue()
    precondition(choices.map(\.id) == [Fixture.second, Fixture.first])

    let selected = access.selectingCourse(Fixture.second)!
    let reloaded = try JSONDecoder().decode(LearnerAccess.self, from: JSONEncoder().encode(selected))
    precondition(reloaded.pathID == Fixture.second && reloaded.courseIDs == access.courseIDs)
    let secondCourse = api.withAccess(reloaded)
    precondition(secondCourse.storageScope != api.storageScope)
    precondition(secondCourse.storageScope.hasPrefix(AveliusService.host + ".v2."))
    precondition(api.storageScope(for: Fixture.second) == secondCourse.storageScope)
    let course = try await secondCourse.publishedCourse()
    precondition(course?.versionId == Fixture.publication)
    precondition(course?.steps.first?.title == "Greeting a patient")
    precondition(course?.steps.first?.status == "completed")
    precondition(course?.steps.first?.portraitKey == "avatar-01-v1")
    precondition(course?.lessonIndex(selecting: nil) == 0)
    precondition(course?.lessonIndex(selecting: Fixture.laterLesson) == 1)
    precondition(course?.lessons.last?.description == "Explain the next steps.")
    precondition(course?.lessons.last?.steps.first?.status == "locked")
    precondition(course?.lessons.last?.steps.first?.canStart == false)
    let progress = try await secondCourse.liveProgress(for: Fixture.step)
    let goal = progress.objectives[0]
    precondition(goal.status == .partlyDemonstrated)
    precondition(progress.changes(since: nil).map(\.id) == [Fixture.first])
    precondition(progress.changes(since: progress).isEmpty)
    let other = progress.objectives[1]
    let complete = PracticeObjective(id: other.id, label: other.label, status: .demonstrated)
    let updated = PracticeProgress(revision: progress.revision, objectives: [goal, complete])
    precondition(updated.changes(since: progress).map(\.id) == [Fixture.second])
    let correction = PracticeProgress(revision: progress.revision + 1, objectives: [goal, other])
    precondition(correction.changes(since: updated).map(\.status) == [.pending])
    precondition(updated.changes(since: correction).isEmpty)

    do {
      _ = try await api.withAccess(single).courseCatalogue()
      preconditionFailure("An unauthenticated response must not be presented as an empty catalogue.")
    } catch let error as ClientError {
      precondition(error.status == 401)
    }
  }

  private static func verifyAccountAccess() async throws {
    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [AccountProtocol.self]
    let base = API(session: URLSession(configuration: config))
    let preview = try await base.resolveInvite(code: AccountFixture.invitation)
    precondition(!preview.enrolled && preview.publicationId == nil)
    do {
      _ = try await base.signInLearner(
        email: "sam@example.test", password: "fictional rejected password 7", displayName: "Sam Lane")
      preconditionFailure("A rejected registration must surface its password error.")
    } catch let error as ClientError {
      precondition(error.status == 422 && error.code == "invalid_fields")
      precondition(error.fieldMessages["/password"] == "Choose a less common password.")
    }
    let initial = try await base.signInLearner(email: "sam@example.test", password: "  fictional passphrase 7  ", displayName: "Sam Lane")
    precondition(initial.account.name == "Sam Lane")
    let store = AccountFixture.state.store
    let saved = LearnerRefreshCredential(token: initial.refreshToken)
    try store.save(saved)
    let credentials = LearnerCredentials(api: base, store: store, credential: saved, session: initial)
    do {
      _ = try await credentials.authorizedSession()
      preconditionFailure("A lost refresh response must leave the session recoverable.")
    } catch let error as ClientError {
      precondition(error.status == 503)
    }
    let pending = try store.load()!
    precondition(pending.token == saved.token && pending.operationID != nil)

    // Recreate the credentials owner as on relaunch and share one rotation across readers.
    let restored = LearnerCredentials(api: base, store: store, credential: pending)
    let learner = base.withAccount(initial.account, credentials: restored)
    async let first = learner.courseCatalogue()
    async let second = learner.courseCatalogue()
    let (firstResult, secondResult) = try await (first, second)
    precondition(firstResult.map(\.id) == [Fixture.unpublished] && secondResult.first?.publicationId == nil)
    AccountFixture.state.verifyRecoveredRotation()
    let selected = learner.selectingCourse(Fixture.unpublished)
    precondition(selected.storageScope != learner.storageScope && selected.accountStorageScope == learner.accountStorageScope)

    do {
      _ = try await learner.enroll(code: AccountFixture.invitation)
      preconditionFailure("An unkeyed enrollment write must not be replayed automatically.")
    } catch let error as ClientError {
      precondition(error.status == 401)
    }
    let enrolled = try await learner.enroll(code: AccountFixture.invitation)
    precondition(enrolled.enrolled && enrolled.id == preview.id)
    _ = try await selected.data(
      "attempts/fixture-attempt/end", method: "POST", body: ["reason": "ended_by_student"],
      retryAfterRefresh: true)

    let revocation = try await restored.close()
    try await base.revokeLearner(revocation)
    do {
      _ = try await learner.courseCatalogue()
      preconditionFailure("A closed session must not send protected requests.")
    } catch let error as ClientError {
      precondition(error.code == ClientError.expiredSession.code)
    }

    let revokedRecord = LearnerRefreshCredential(token: "refresh-revoked")
    try store.save(revokedRecord)
    let revoked = LearnerCredentials(api: base, store: store, credential: revokedRecord)
    do {
      _ = try await revoked.authorizedSession()
      preconditionFailure("A revoked refresh must require sign-in.")
    } catch let error as ClientError {
      let hasExpired = await revoked.expired
      let remaining = try store.load()
      precondition(error.code == ClientError.expiredSession.code && hasExpired && remaining == nil)
    }
  }
}
