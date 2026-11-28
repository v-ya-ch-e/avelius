import CryptoKit
import Foundation
import Security

struct ClientError: LocalizedError {
  let message: String
  var status = 0
  var code = ""
  var errorDescription: String? { message }
}
private final class DirectConnection: NSObject, URLSessionTaskDelegate {
  func urlSession(
    _ session: URLSession, task: URLSessionTask,
    willPerformHTTPRedirection response: HTTPURLResponse,
    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void
  ) { completionHandler(nil) }
}
struct LearnerAccess: Codable {
  let token: String
  let pathID: String
  let subject: String

  init(token input: String, path: String) throws {
    let token = input.trimmingCharacters(in: .whitespacesAndNewlines)
    let parts = token.split(separator: ".")
    guard parts.count == 3 else {
      throw ClientError(message: "Enter a team-issued learner credential.")
    }
    var payload = String(parts[1]).replacingOccurrences(of: "-", with: "+").replacingOccurrences(
      of: "_", with: "/")
    payload += String(repeating: "=", count: (4 - payload.count % 4) % 4)
    // Routing hint only. Cases and Encounters verify the signature, expiry and grant.
    guard let data = Data(base64Encoded: payload),
      let claims = try JSONSerialization.jsonObject(with: data) as? [String: Any],
      claims["role"] as? String == "learner", let sub = claims["sub"] as? String,
      let grants = claims["path_ids"] as? [String], !grants.isEmpty
    else {
      throw ClientError(message: "This credential needs learner access to a published path.")
    }
    let chosen = path.isEmpty && grants.count == 1 ? grants[0] : path
    guard let id = UUID(uuidString: chosen),
      grants.contains(where: { $0.lowercased() == chosen.lowercased() })
    else {
      throw ClientError(message: "Enter a path ID included in your learner credential.")
    }
    self.token = token
    self.pathID = id.uuidString.lowercased()
    self.subject = sub
  }

  private static let query: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: "app.avelius.learner.live",
    kSecAttrAccount as String: "learner",
  ]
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

struct PublishedPath: Decodable {
  struct Step: Decodable {
    let stepId, mode, title, patientName, portraitKey, task: String
    let situation, topic, clinicalArea: String?
    let objectives: [String]?
    let estimatedMinutes: Int
  }
  let pathId, title: String
  let publicationId: String?
  let steps: [Step]
}
struct PublishedProgress: Decodable {
  struct Activity: Decodable {
    let stepId: String
    let completed, canStart: Bool?
    let latestFinishedAttemptId: String?
  }
  let pathId, publicationId: String
  let steps: [Activity]
}
struct API {
  static let baseURL = URL(string: "https://doubleu.team/v1/")!
  let access: LearnerAccess?
  var storageScope: String {
    guard let access else { return "doubleu.team.v1.demo" }
    let identity = Data((access.subject + "/" + access.pathID).utf8)
    return "doubleu.team.v2."
      + SHA256.hash(data: identity).map { String(format: "%02x", $0) }.joined()
  }
  private static let transport = URLSession(
    configuration: .ephemeral, delegate: DirectConnection(), delegateQueue: nil)
  private let session: URLSession
  init(session: URLSession? = nil, access: LearnerAccess? = nil) {
    self.access = access
    self.session = session ?? Self.transport
  }
  func withAccess(_ access: LearnerAccess?) -> API { API(session: session, access: access) }
  func learningPath() async throws -> LearningPath? {
    guard let access else { return try await fetch("learn/path", PathResponse.self).path }
    let route = "paths/" + access.pathID
    let path: PublishedPath
    do { path = try await fetch(route, PublishedPath.self) }
    catch let error as ClientError where error.status == 404 { return nil }
    guard let publication = path.publicationId else { return nil }
    let progress = try await fetch(
      route + "/progress?publication_id=" + publication, PublishedProgress.self)
    guard path.pathId == access.pathID, progress.pathId == path.pathId,
      progress.publicationId == publication,
      progress.steps.map(\.stepId) == path.steps.map(\.stepId)
    else {
      throw ClientError(message: "The published path changed. Refreshing progress.")
    }
    var previousPassed = true
    let steps = zip(path.steps, progress.steps).map { step, activity in
      let complete = activity.completed == true
      let unlocked = activity.canStart ?? previousPassed
      previousPassed = previousPassed && complete
      let portrait = step.portraitKey.components(separatedBy: "-v").first ?? step.portraitKey
      return LearningStep(
        id: step.stepId, kind: step.mode, title: step.title, topic: step.topic ?? step.title,
        patientName: step.patientName, portraitKey: portrait,
        brief: [step.situation, step.task].compactMap { $0 }.joined(separator: "\n\n"),
        status: complete ? "completed" : unlocked ? "current" : "locked", ageYears: nil,
        estimatedMinutes: step.estimatedMinutes,
        objectives: step.mode == "exam" ? [] : step.objectives ?? [],
        canStart: unlocked, latestAttemptId: activity.latestFinishedAttemptId, briefPresentation: nil,
        clinicalArea: step.clinicalArea)
    }
    return LearningPath(versionId: publication, title: path.title, steps: steps)
  }
  static let decoder: JSONDecoder = {
    let d = JSONDecoder()
    d.keyDecodingStrategy = .convertFromSnakeCase
    return d
  }()
  func fetch<T: Decodable>(
    _ route: String, _ type: T.Type, method: String = "GET", body: [String: Any]? = nil,
    key: String? = nil
  ) async throws -> T {
    try Self.decoder.decode(type, from: await data(route, method: method, body: body, key: key))
  }
  @discardableResult func data(
    _ route: String, method: String = "GET", body: [String: Any]? = nil, key: String? = nil
  ) async throws -> Data {
    let base = access == nil ? Self.baseURL : URL(string: "https://doubleu.team/v2/")!
    guard let url = URL(string: route, relativeTo: base)?.absoluteURL, url.scheme == base.scheme,
      url.host == base.host, url.port == base.port, url.user == nil, url.password == nil,
      url.path.hasPrefix(base.path)
    else {
      throw ClientError(message: "Invalid endpoint.")
    }
    var request = URLRequest(
      url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 12)
    request.httpMethod = method
    if let access {
      request.setValue("Bearer " + access.token, forHTTPHeaderField: "Authorization")
    }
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
      throw ClientError(
        message: object?["message"] as? String ?? "Request failed (HTTP " + String(http.statusCode)
          + ").", status: http.statusCode, code: object?["code"] as? String ?? "")
    }
    return bytes
  }
}
