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
    let parts = token.split(separator: ".")
    guard parts.count == 3 else { return nil }
    var payload = String(parts[1]).replacingOccurrences(of: "-", with: "+").replacingOccurrences(
      of: "_", with: "/")
    payload += String(repeating: "=", count: (4 - payload.count % 4) % 4)
    // Cases and Encounters verify the signature, expiry and grant on every request.
    guard let data = Data(base64Encoded: payload),
      let claims = try? API.decoder.decode(Claims.self, from: data), claims.role == "learner"
    else { return nil }
    return claims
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

struct CourseChoice: Decodable, Identifiable {
  let pathId, title: String
  let publicationId: String?
  var id: String { pathId }
}

struct PublishedCourse: Decodable {
  struct Step: Decodable {
    let stepId, mode, title, patientName, portraitKey, task: String
    let situation, topic, clinicalArea: String?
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
  static let host = "doubleu.team"
  private static let baseURL = URL(string: "https://\(host)/v2/")!
  let access: LearnerAccess?
  var storageScope: String { storageScope(for: access?.pathID) }
  func storageScope(for pathID: String?) -> String {
    guard let access else { return Self.host + ".v1.demo" } // Preserve existing offline timeline preferences.
    let identity = Data((access.subject + "/" + (pathID ?? access.pathID)).utf8)
    return Self.host + ".v2."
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
  func publishedCourseChoices() async throws -> [CourseChoice] {
    guard let access else { return [] }
    return try await withThrowingTaskGroup(of: CourseChoice?.self) { group in
      for id in access.courseIDs {
        group.addTask {
          do {
            let choice = try await fetch("paths/" + id, CourseChoice.self)
            guard choice.id == id else {
              throw ClientError(message: "The course list could not be verified.")
            }
            return choice.publicationId == nil ? nil : choice
          } catch let error as ClientError where error.status == 404 {
            return nil
          }
        }
      }
      var choices: [CourseChoice] = []
      for try await choice in group {
        if let choice { choices.append(choice) }
      }
      return choices.sorted {
        let order = $0.title.localizedStandardCompare($1.title)
        return order == .orderedSame ? $0.id < $1.id : order == .orderedAscending
      }
    }
  }

  func publishedCourse() async throws -> Course? {
    guard let access else { return nil }
    let route = "paths/" + access.pathID
    let path: PublishedCourse
    do { path = try await fetch(route, PublishedCourse.self) }
    catch let error as ClientError where error.status == 404 { return nil }
    guard let publication = path.publicationId else { return nil }
    let progress = try await fetch(
      route + "/progress?publication_id=" + publication, PublishedProgress.self)
    let stepIDs = path.steps.map(\.stepId)
    guard path.pathId == access.pathID, progress.pathId == path.pathId,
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
      let portrait = step.portraitKey.components(separatedBy: "-v").first ?? step.portraitKey
      return LearningStep(
        id: step.stepId, kind: step.mode, title: step.title, topic: step.topic ?? step.title,
        patientName: step.patientName, portraitKey: portrait,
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
    guard let access else { throw ClientError(message: "Connect your learner account first.") }
    let base = Self.baseURL
    guard let url = URL(string: route, relativeTo: base)?.absoluteURL, url.scheme == base.scheme,
      url.host == base.host, url.port == base.port, url.user == nil, url.password == nil,
      url.path.hasPrefix(base.path)
    else {
      throw ClientError(message: "Invalid endpoint.")
    }
    var request = URLRequest(
      url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 12)
    request.httpMethod = method
    request.setValue("Bearer " + access.token, forHTTPHeaderField: "Authorization")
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
