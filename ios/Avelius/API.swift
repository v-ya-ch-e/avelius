import CryptoKit
import Foundation
import Security

struct ClientError: LocalizedError {
  let message: String
  var status = 0
  var code = ""
  var fieldMessages: [String: String] = [:]
  var errorDescription: String? { message }
  static let expiredSession = Self(message: "Your session ended. Sign in again.", status: 401, code: "session_expired")
}

struct CallInterruption {
  let message: String
  let canReconnect: Bool

  static let connectionLost = Self(message: "The call connection dropped.", canReconnect: true)
  static let audioPaused = Self(message: "Audio is paused. Reconnect when you’re ready to continue.", canReconnect: true)
  static let resumePending = Self(message: "The previous connection is closing. Try reconnecting again shortly.", canReconnect: true)
  static let callEnded = Self(message: "This call can’t be resumed. Finish to review what was saved.", canReconnect: false)

  static func from(_ error: Error) -> Self {
    if let issue = error as? ClientError {
      if ["call_ended", "resume_unavailable", "session_bound"].contains(issue.code) { return .callEnded }
      if issue.code == "resume_pending" { return .resumePending }
      if (500..<600).contains(issue.status) {
        return Self(message: "The call service is temporarily unavailable.", canReconnect: true)
      }
    }
    if error is URLError { return .connectionLost }
    return Self(message: error.localizedDescription, canReconnect: true)
  }
}

private final class DirectConnection: NSObject, URLSessionTaskDelegate {
  func urlSession(
    _ session: URLSession, task: URLSessionTask,
    willPerformHTTPRedirection response: HTTPURLResponse,
    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void
  ) { completionHandler(nil) }
}
struct LearnerAccess: Codable {
  private struct Claims: Decodable {
    let role, sub: String
    let pathIds: [String]

    var courseIDs: [String] {
      var seen = Set<String>()
      return pathIds.compactMap { UUID(uuidString: $0)?.uuidString.lowercased() }
        .filter { seen.insert($0).inserted }
    }
  }

  let token: String
  let pathID: String
  let subject: String
  var courseIDs: [String] { Self.claims(from: token)?.courseIDs ?? [] }

  init(token input: String) throws {
    let token = input.trimmingCharacters(in: .whitespacesAndNewlines)
    guard let claims = Self.claims(from: token), let first = claims.courseIDs.first else {
      throw ClientError(message: "Enter a team-issued credential with learner access to a course.")
    }
    self.init(token: token, pathID: first, subject: claims.sub)
  }

  private init(token: String, pathID: String, subject: String) {
    self.token = token
    self.pathID = pathID
    self.subject = subject
  }

  func selectingCourse(_ id: String) -> Self? {
    guard courseIDs.contains(id) else { return nil }
    return Self(token: token, pathID: id, subject: subject)
  }

  private static func claims(from token: String) -> Claims? {
    // Cases and Encounters verify the signature, expiry and grant on every request.
    guard let claims = tokenClaims(token, Claims.self), claims.role == "learner" else { return nil }
    return claims
  }

  private static let query: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: keychainService,
    kSecAttrAccount as String: "learner",
  ]
  static let keychainService = API.localStorageKey("app.avelius.learner.live")
  static func load() -> Self? {
    var request = query
    request[kSecReturnData as String] = true
    var item: CFTypeRef?
    guard SecItemCopyMatching(request as CFDictionary, &item) == errSecSuccess,
      let data = item as? Data
    else { return nil }
    return try? JSONDecoder().decode(Self.self, from: data)
  }
  static func save(_ access: Self?) throws {
    guard let access else {
      let status = SecItemDelete(query as CFDictionary)
      guard status == errSecSuccess || status == errSecItemNotFound else {
        throw ClientError(message: "Could not clear this credential.")
      }
      return
    }
    let values: [String: Any] = [
      kSecValueData as String: try JSONEncoder().encode(access),
      kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
    ]
    var status = SecItemUpdate(query as CFDictionary, values as CFDictionary)
    if status == errSecItemNotFound {
      status = SecItemAdd(query.merging(values) { _, new in new } as CFDictionary, nil)
    }
    guard status == errSecSuccess else {
      throw ClientError(message: "Could not save the learner credential.")
    }
  }
}

private func tokenClaims<T: Decodable>(_ token: String, _ type: T.Type) -> T? {
  let parts = token.split(separator: ".")
  guard parts.count == 3 else { return nil }
  var payload = String(parts[1]).replacingOccurrences(of: "-", with: "+")
    .replacingOccurrences(of: "_", with: "/")
  payload += String(repeating: "=", count: (4 - payload.count % 4) % 4)
  guard let data = Data(base64Encoded: payload) else { return nil }
  return try? API.decoder.decode(type, from: data)
}

struct LearnerAccount: Decodable, Equatable, Sendable {
  let id, subject, role, displayName, email: String
  var name: String { displayName }
}

struct LearnerSession: Decodable, Sendable {
  let account: LearnerAccount
  let accessToken, refreshToken: String
  let accessExpiresAt: Date

  func validate() throws {
    guard account.role == "learner", UUID(uuidString: account.id) != nil,
      !account.subject.isEmpty, !accessToken.isEmpty, !refreshToken.isEmpty else {
      throw ClientError(message: "The learner session could not be verified.")
    }
  }
}

struct LearnerRefreshCredential: Codable, Equatable, Sendable {
  let token: String
  var operationID: String?
}

struct LearnerRefreshStore: Sendable {
  let load: @Sendable () throws -> LearnerRefreshCredential?
  let save: @Sendable (LearnerRefreshCredential?) throws -> Void

  static let keychainService = API.localStorageKey("app.avelius.learner.account")

  private static var query: [String: Any] {
    [kSecClass as String: kSecClassGenericPassword,
     kSecAttrService as String: keychainService,
     kSecAttrAccount as String: "learner"]
  }

  static let keychain = Self(load: {
    var request = query
    request[kSecReturnData as String] = true
    var item: CFTypeRef?
    let status = SecItemCopyMatching(request as CFDictionary, &item)
    if status == errSecItemNotFound { return nil }
    guard status == errSecSuccess, let data = item as? Data,
      let credential = try? JSONDecoder().decode(LearnerRefreshCredential.self, from: data)
    else { throw ClientError(message: "Could not read the learner session from this device.") }
    return credential
  }, save: { credential in
    let query = query
    guard let credential else {
      let status = SecItemDelete(query as CFDictionary)
      guard status == errSecSuccess || status == errSecItemNotFound else {
        throw ClientError(message: "Could not remove the learner session from this device.")
      }
      return
    }
    let values: [String: Any] = [
      kSecValueData as String: try JSONEncoder().encode(credential),
      kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
    ]
    var status = SecItemUpdate(query as CFDictionary, values as CFDictionary)
    if status == errSecItemNotFound {
      status = SecItemAdd(query.merging(values) { _, new in new } as CFDictionary, nil)
    }
    guard status == errSecSuccess else {
      throw ClientError(message: "Could not save the learner session on this device.")
    }
  })
}

actor LearnerCredentials {
  struct Revocation: Sendable {
    let previous: LearnerRefreshCredential
    let rotation: Task<LearnerSession, Error>?
  }

  private let api: API
  private let store: LearnerRefreshStore
  private var credential: LearnerRefreshCredential
  private var session: LearnerSession?
  private var rotation: Task<LearnerSession, Error>?
  private(set) var expired = false
  private var closed = false

  init(api: API, store: LearnerRefreshStore, credential: LearnerRefreshCredential, session: LearnerSession? = nil) {
    self.api = api
    self.store = store
    self.credential = credential
    self.session = session
  }

  func checkOpen() throws {
    try Task.checkCancellation()
    guard !expired, !closed else { throw ClientError.expiredSession }
  }

  func authorizedSession(replacing rejected: String? = nil) async throws -> LearnerSession {
    try Task.checkCancellation()
    guard !expired, !closed else { throw ClientError.expiredSession }
    if let session, session.accessToken != rejected,
      session.accessExpiresAt.timeIntervalSinceNow > 30, rotation == nil
    { return session }
    let running: Task<LearnerSession, Error>
    if let rotation {
      running = rotation
    } else {
      running = Task { try await rotate() }
      rotation = running
    }
    let next = try await running.value
    try Task.checkCancellation()
    guard !closed else { throw ClientError.expiredSession }
    return next
  }

  private func rotate() async throws -> LearnerSession {
    defer { rotation = nil }
    guard !closed, !expired else { throw ClientError.expiredSession }
    let operationID = credential.operationID ?? UUID().uuidString.lowercased()
    if credential.operationID == nil {
      let pending = LearnerRefreshCredential(token: credential.token, operationID: operationID)
      try store.save(pending)
      credential = pending
    }
    let next: LearnerSession
    do {
      next = try await api.rotateLearner(credential.token, operationID: operationID)
    } catch let error as ClientError where error.status == 401 {
      if !closed {
        expired = true
        try? store.save(nil)
      }
      throw ClientError.expiredSession
    }
    guard !closed else { return next }
    guard session == nil || (session?.account.id == next.account.id && session?.account.subject == next.account.subject)
    else { throw ClientError(message: "The learner session could not be verified.") }
    let replacement = LearnerRefreshCredential(token: next.refreshToken)
    try store.save(replacement)
    credential = replacement
    session = next
    return next
  }

  func close() throws -> Revocation {
    try store.save(nil)
    closed = true
    session = nil
    return Revocation(previous: credential, rotation: rotation)
  }
}

struct CourseChoice: Decodable, Identifiable {
  let pathId, title: String
  let publicationId: String?
  let enrolled: Bool
  var id: String { pathId }
  fileprivate var hasValidIdentity: Bool {
    UUID(uuidString: pathId)?.uuidString.lowercased() == pathId
  }

  fileprivate struct LegacyProjection: Decodable {
    let pathId, title: String
    let publicationId: String?
  }
}

struct PublishedCourse: Decodable {
  struct Step: Decodable {
    let stepId, mode, title, patientName, portraitKey, task: String
    let situation, clinicalArea: String?
    let objectives: [String]?
    let estimatedMinutes: Int
  }
  let pathId, title: String
  let publicationId: String?
  let steps: [Step]
  let lessons: [Course.LessonLayout]?
}
struct PublishedProgress: Decodable {
  struct Activity: Decodable {
    let stepId: String
    let completed, canStart: Bool
    let latestFinishedAttemptId: String?
  }
  let pathId, publicationId: String
  let steps: [Activity]
}
struct API {
  private static let baseURL = URL(string: "https://\(AveliusService.host)/v2/")!
  static let mediaOrigin = URL(string: "wss://\(AveliusService.host)")!

  static func localStorageKey(_ productionKey: String) -> String {
    let host = AveliusService.host
    return host == AveliusService.productionHost ? productionKey : productionKey + "." + host
  }
  let access: LearnerAccess?
  let credentials: LearnerCredentials?
  let subject: String?
  let pathID: String?
  var storageScope: String { storageScope(for: pathID) }
  var accountStorageScope: String { storageScope(for: nil) }
  func storageScope(for pathID: String?) -> String {
    let host = AveliusService.host
    guard let subject else { return host + ".v1.demo" }
    let identity = Data((subject + "/" + (pathID ?? "")).utf8)
    return host + ".v2."
      + SHA256.hash(data: identity).map { String(format: "%02x", $0) }.joined()
  }
  private static let transport: URLSession = {
    let configuration = URLSessionConfiguration.ephemeral
    configuration.httpShouldSetCookies = false
    return URLSession(configuration: configuration, delegate: DirectConnection(), delegateQueue: nil)
  }()
  private let session: URLSession
  init(session: URLSession? = nil, access: LearnerAccess? = nil) {
    self.access = access
    credentials = nil
    subject = access?.subject
    pathID = access?.pathID
    self.session = session ?? Self.transport
  }
  private init(session: URLSession, credentials: LearnerCredentials, subject: String, pathID: String?) {
    self.session = session
    self.credentials = credentials
    self.subject = subject
    self.pathID = pathID
    access = nil
  }
  func withAccess(_ access: LearnerAccess?) -> API { API(session: session, access: access) }
  func withAccount(_ account: LearnerAccount, credentials: LearnerCredentials) -> API {
    API(session: session, credentials: credentials, subject: account.subject, pathID: nil)
  }
  func selectingCourse(_ id: String?) -> API {
    if let credentials, let subject {
      return API(session: session, credentials: credentials, subject: subject, pathID: id)
    }
    return withAccess(id.flatMap { access?.selectingCourse($0) })
  }
  func isSameAccount(as other: API) -> Bool {
    if let credentials { return credentials === other.credentials }
    return other.credentials == nil && access?.token == other.access?.token
  }
  func signInLearner(email: String, password: String, displayName: String? = nil) async throws -> LearnerSession {
    var body = ["email": email, "password": password]
    if let displayName { body["display_name"] = displayName }
    return try await learnerSession(displayName == nil ? "login" : "register", body: body)
  }
  fileprivate func rotateLearner(_ token: String, operationID: String) async throws -> LearnerSession {
    try await learnerSession("refresh", body: ["refresh_token": token, "operation_id": operationID])
  }
  private func learnerSession(_ operation: String, body: [String: String]) async throws -> LearnerSession {
    let result = try await request("auth/learner/" + operation, method: "POST", body: body)
    let learner = try Self.decoder.decode(LearnerSession.self, from: result)
    try learner.validate()
    return learner
  }
  func revokeLearner(_ revocation: LearnerCredentials.Revocation) async throws {
    var rotated = try? await revocation.rotation?.value
    if rotated == nil, let operation = revocation.previous.operationID {
      rotated = try? await rotateLearner(revocation.previous.token, operationID: operation)
    }
    let token = rotated?.refreshToken ?? revocation.previous.token
    _ = try await request("auth/learner/logout", method: "POST", body: ["refresh_token": token])
  }
  func resolveInvite(code: String) async throws -> CourseChoice {
    let body = ["code": code]
    let choice: CourseChoice
    if credentials != nil {
      choice = try await fetch("enrollment/invites/resolve", CourseChoice.self, method: "POST", body: body, retryAfterRefresh: true)
    } else {
      let result = try await request("enrollment/invites/resolve", method: "POST", body: body)
      choice = try Self.decoder.decode(CourseChoice.self, from: result)
    }
    guard choice.hasValidIdentity else { throw ClientError(message: "The course invitation could not be verified.") }
    return choice
  }
  func enroll(code: String) async throws -> CourseChoice {
    guard credentials != nil else { throw ClientError(message: "Sign in to enroll in this course.") }
    let choice = try await fetch("enrollment/enroll", CourseChoice.self, method: "POST", body: ["code": code])
    guard choice.enrolled, choice.hasValidIdentity else {
      throw ClientError(message: "The course enrollment could not be verified.")
    }
    return choice
  }
  func courseCatalogue() async throws -> [CourseChoice] {
    if credentials != nil {
      struct Catalogue: Decodable { let courses: [CourseChoice] }
      let catalogue = try await fetch("learner/courses", Catalogue.self)
      let enrolled = catalogue.courses.filter(\.enrolled)
      guard Set(enrolled.map(\.id)).count == enrolled.count, enrolled.allSatisfy(\.hasValidIdentity) else {
        throw ClientError(message: "The course list could not be verified.")
      }
      return enrolled.sorted(by: Self.courseOrder)
    }
    guard let access else { return [] }
    return try await withThrowingTaskGroup(of: CourseChoice?.self) { group in
      for id in access.courseIDs {
        group.addTask {
          do {
            let choice = try await fetch("paths/" + id, CourseChoice.LegacyProjection.self)
            guard choice.pathId == id else {
              throw ClientError(message: "The course list could not be verified.")
            }
            guard let publication = choice.publicationId else { return nil }
            return CourseChoice(pathId: id, title: choice.title, publicationId: publication, enrolled: true)
          } catch let error as ClientError where error.status == 404 {
            return nil
          }
        }
      }
      var choices: [CourseChoice] = []
      for try await choice in group {
        if let choice { choices.append(choice) }
      }
      return choices.sorted(by: Self.courseOrder)
    }
  }
  static func courseOrder(_ left: CourseChoice, _ right: CourseChoice) -> Bool {
    let order = left.title.localizedStandardCompare(right.title)
    return order == .orderedSame ? left.id < right.id : order == .orderedAscending
  }

  func publishedCourse() async throws -> Course? {
    guard let pathID else { return nil }
    let route = "paths/" + pathID
    let path: PublishedCourse
    do { path = try await fetch(route, PublishedCourse.self) }
    catch let error as ClientError where error.status == 404 { return nil }
    guard let publication = path.publicationId else { return nil }
    let progress = try await fetch(
      route + "/progress?publication_id=" + publication, PublishedProgress.self)
    let stepIDs = path.steps.map(\.stepId)
    guard path.pathId == pathID, progress.pathId == path.pathId,
      progress.publicationId == publication,
      progress.steps.map(\.stepId) == stepIDs, Set(stepIDs).count == stepIDs.count
    else {
      throw ClientError(message: "The published course changed. Refreshing progress.")
    }
    if let lessons = path.lessons {
      guard lessons.flatMap(\.stepIds) == stepIDs, lessons.allSatisfy({ !$0.stepIds.isEmpty }),
        Set(lessons.map(\.id)).count == lessons.count
      else { throw ClientError(message: "Course lessons could not be loaded.") }
    }
    let steps = zip(path.steps, progress.steps).map { step, activity in
      LearningStep(
        id: step.stepId, kind: step.mode, title: step.title,
        patientName: step.patientName, portraitKey: step.portraitKey,
        brief: [step.situation, step.task].compactMap { $0 }.joined(separator: "\n\n"),
        status: activity.completed ? "completed" : activity.canStart ? "current" : "locked", ageYears: nil,
        estimatedMinutes: step.estimatedMinutes,
        objectives: step.mode == "exam" ? [] : step.objectives ?? [],
        canStart: activity.canStart, latestAttemptId: activity.latestFinishedAttemptId, briefPresentation: nil,
        lessonTitle: step.clinicalArea)
    }
    return Course(versionId: publication, title: path.title, steps: steps, layout: path.lessons)
  }
  static let decoder: JSONDecoder = {
    let d = JSONDecoder()
    d.keyDecodingStrategy = .convertFromSnakeCase
    d.dateDecodingStrategy = .custom { decoder in
      let container = try decoder.singleValueContainer()
      let timestamp = try container.decode(String.self)
      let format = ISO8601DateFormatter()
      format.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
      if let date = format.date(from: timestamp) { return date }
      format.formatOptions = [.withInternetDateTime]
      guard let date = format.date(from: timestamp) else {
        throw DecodingError.dataCorruptedError(in: container, debugDescription: "Expected an ISO 8601 timestamp.")
      }
      return date
    }
    return d
  }()
  func joinCall(_ attempt: String, liveProgress: Bool, reconnecting: Bool = false) async throws -> JoinCredential {
    let query = liveProgress ? "?live_progress=true" : ""
    let route = "attempts/" + attempt + "/join" + query
    // Allow the relay's 15-second device idle timeout and its old-epoch evidence drain.
    let retryUntil = ContinuousClock.now.advanced(by: .seconds(reconnecting ? 20 : 5))
    while true {
      try Task.checkCancellation()
      do {
        return try await fetch(route, JoinCredential.self, method: "POST", retryAfterRefresh: true)
      } catch {
        let waitingForRelay = (error as? ClientError)?.code == "resume_pending"
        let networkCodes: [URLError.Code] = [
          .networkConnectionLost, .notConnectedToInternet, .timedOut,
          .cannotConnectToHost, .cannotFindHost, .dnsLookupFailed,
        ]
        let waitingForNetwork = reconnecting && (error as? URLError).map { networkCodes.contains($0.code) } == true
        guard ContinuousClock.now < retryUntil, waitingForRelay || waitingForNetwork else { throw error }
        try await Task.sleep(for: .milliseconds(400))
      }
    }
  }

  func liveProgress(for attempt: String) async throws -> PracticeProgress {
    try await fetch("attempts/" + attempt + "/live-progress", PracticeProgress.self)
  }
  func fetch<T: Decodable>(
    _ route: String, _ type: T.Type, method: String = "GET", body: [String: Any]? = nil,
    key: String? = nil, retryAfterRefresh: Bool = false
  ) async throws -> T {
    try Self.decoder.decode(type, from: await data(route, method: method, body: body, key: key, retryAfterRefresh: retryAfterRefresh))
  }
  @discardableResult func data(
    _ route: String, method: String = "GET", body: [String: Any]? = nil, key: String? = nil,
    retryAfterRefresh: Bool = false
  ) async throws -> Data {
    if let credentials {
      let token = try await credentials.authorizedSession().accessToken
      do {
        let result = try await request(route, method: method, body: body, key: key, bearer: token)
        try await credentials.checkOpen()
        return result
      } catch let error as ClientError where error.status == 401 {
        let replacement = try await credentials.authorizedSession(replacing: token).accessToken
        guard method == "GET" || key != nil || retryAfterRefresh else { throw error }
        let result = try await request(route, method: method, body: body, key: key, bearer: replacement)
        try await credentials.checkOpen()
        return result
      }
    }
    guard let access else { throw ClientError(message: "Sign in to your learner account first.") }
    return try await request(route, method: method, body: body, key: key, bearer: access.token)
  }

  private func request(
    _ route: String, method: String, body: [String: Any]? = nil, key: String? = nil, bearer: String? = nil
  ) async throws -> Data {
    let base = Self.baseURL
    guard let url = URL(string: route, relativeTo: base)?.absoluteURL, url.scheme == base.scheme,
      url.host == base.host, url.port == base.port, url.user == nil, url.password == nil, url.fragment == nil,
      url.path.hasPrefix(base.path)
    else {
      throw ClientError(message: "Invalid endpoint.")
    }
    var request = URLRequest(
      url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 12)
    request.httpMethod = method
    request.setValue(bearer.map { "Bearer " + $0 }, forHTTPHeaderField: "Authorization")
    request.setValue(key, forHTTPHeaderField: "Idempotency-Key")
    if let body {
      request.setValue("application/json", forHTTPHeaderField: "Content-Type")
      request.httpBody = try JSONSerialization.data(withJSONObject: body)
    }
    let (bytes, response) = try await session.data(for: request)
    guard let http = response as? HTTPURLResponse else {
      throw ClientError(message: "The server could not be reached.")
    }
    guard (200..<300).contains(http.statusCode) else {
      let object =
        (try? JSONSerialization.jsonObject(with: bytes) as? [String: Any])?["error"]
        as? [String: Any]
      let fieldMessages = (object?["fields"] as? [[String: Any]] ?? []).compactMap { field -> (String, String)? in
        guard let path = field["path"] as? String, let message = field["message"] as? String else {
          return nil
        }
        return (path, message)
      }
      throw ClientError(
        message: object?["message"] as? String ?? "Request failed (HTTP " + String(http.statusCode)
          + ").", status: http.statusCode, code: object?["code"] as? String ?? "",
        fieldMessages: Dictionary(fieldMessages, uniquingKeysWith: { first, _ in first }))
    }
    return bytes
  }
}
