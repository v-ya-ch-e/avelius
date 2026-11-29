import Foundation

struct LearnerInviteCode: Hashable {
  let value: String
  static let host = "doubleu.team"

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
    return components.scheme?.lowercased() == "https" && components.host?.lowercased() == host
      && components.port == nil && components.user == nil && components.password == nil
      && components.percentEncodedPath == "/join"
  }
}
