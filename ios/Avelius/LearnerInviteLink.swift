import Foundation

enum AveliusService {
  static let productionHost = "doubleu.team"
  static let host: String = {
    guard let value = Bundle.main.object(forInfoDictionaryKey: "AveliusServiceHost") else {
      return productionHost
    }
    guard let configured = value as? String, let host = validatedHost(configured) else {
      preconditionFailure("AveliusServiceHost must be a DNS hostname without a port.")
    }
    return host
  }()

  static func validatedHost(_ value: String) -> String? {
    guard value.utf8.count <= 253 else { return nil }
    let labels = value.split(separator: ".", omittingEmptySubsequences: false)
    let labelPattern = #"\A[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\z"#
    guard labels.count > 1, let suffix = labels.last,
      suffix.range(of: "[A-Za-z]", options: .regularExpression) != nil,
      labels.allSatisfy({ $0.range(of: labelPattern, options: .regularExpression) != nil })
    else { return nil }
    return value.lowercased()
  }
}

struct LearnerInviteCode: Hashable {
  let value: String

  init?(input: String) {
    let text = input.trimmingCharacters(in: .whitespacesAndNewlines)
    if let url = URL(string: text), Self.isJoinURL(url) {
      self.init(url: url)
    } else {
      self.init(code: text)
    }
  }

  init?(url: URL) {
    guard Self.isJoinURL(url), let components = URLComponents(
      url: url, resolvingAgainstBaseURL: false
    ), components.percentEncodedQuery == nil,
      let fragment = components.percentEncodedFragment, fragment.hasPrefix("code=")
    else { return nil }
    self.init(code: String(fragment.dropFirst("code=".count)))
  }

  private init?(code: String) {
    guard (32...128).contains(code.utf8.count), code.utf8.allSatisfy({
      switch $0 {
      case 45, 48...57, 65...90, 95, 97...122: true
      default: false
      }
    }) else { return nil }
    value = code
  }

  static func isJoinURL(_ url: URL) -> Bool {
    guard let components = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return false }
    return components.scheme?.lowercased() == "https" && components.host?.lowercased() == AveliusService.host
      && components.port == nil && components.user == nil && components.password == nil
      && components.percentEncodedPath == "/join"
  }
}
