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
struct API {
  let access: Access
  private static let transport = URLSession(
    configuration: .ephemeral, delegate: DirectConnection(), delegateQueue: nil)
  private let session: URLSession
  init(access: Access, session: URLSession? = nil) {
    self.access = access
    self.session = session ?? Self.transport
  }
  static func origin(_ value: String) throws -> URL {
    guard let parts = URLComponents(string: value.trimmingCharacters(in: .whitespacesAndNewlines)),
      parts.scheme?.lowercased() == "https", parts.host?.isEmpty == false, parts.user == nil,
      parts.password == nil,
      parts.query == nil, parts.fragment == nil, ["", "/"].contains(parts.path), let url = parts.url
    else {
      throw ClientError(message: "Enter the deployed HTTPS origin.")
    }
    return url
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
    guard let url = URL(string: "/v1/" + route, relativeTo: access.origin)?.absoluteURL else {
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
  // Isolate pending commands by origin and participant, including after a token is reissued.
  var storageScope: String {
    var subject = access.token
    let pieces = access.token.split(separator: ".")
    if pieces.count == 3 {
      var part = String(pieces[1]).replacingOccurrences(of: "-", with: "+").replacingOccurrences(
        of: "_", with: "/")
      part += String(repeating: "=", count: (4 - part.count % 4) % 4)
      if let data = Data(base64Encoded: part),
        let claims = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
        let sub = claims["sub"] as? String
      {
        subject = sub
      }
    }
    return SHA256.hash(data: Data((access.origin.absoluteString + "|" + subject).utf8)).map {
      String(format: "%02x", $0)
    }.joined()
  }
}
enum Vault {
  private static let query: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "app.avelius.learner",
    kSecAttrAccount as String: "participant",
  ]
  static func load() -> Access? {
    var q = query
    q[kSecReturnData as String] = true
    var data: CFTypeRef?
    guard SecItemCopyMatching(q as CFDictionary, &data) == errSecSuccess, let bytes = data as? Data
    else { return nil }
    return try? JSONDecoder().decode(Access.self, from: bytes)
  }
  static func store(_ access: Access?) throws {
    guard let access else {
      SecItemDelete(query as CFDictionary)
      return
    }
    let bytes = try JSONEncoder().encode(access)
    let values =
      [
        kSecValueData as String: bytes,
        kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
      ] as [String: Any]
    var result = SecItemUpdate(query as CFDictionary, values as CFDictionary)
    if result == errSecItemNotFound {
      result = SecItemAdd(query.merging(values) { _, new in new } as CFDictionary, nil)
    }
    guard result == errSecSuccess else {
      throw ClientError(message: "Could not save access on this device.")
    }
  }
}
