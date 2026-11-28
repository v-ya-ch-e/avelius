import SwiftUI

private struct DesignTokens: Decodable {
  let color: [String: String]
  let radius, space: [String: CGFloat]
}
enum Theme {
  private static let tokens: DesignTokens = {
    guard let url = Bundle.main.url(forResource: "tokens", withExtension: "json"),
      let data = try? Data(contentsOf: url),
      let value = try? JSONDecoder().decode(DesignTokens.self, from: data)
    else {
      preconditionFailure("Missing shared design tokens")
    }
    return value
  }()
  static func color(_ key: String) -> Color {
    let value = UInt32(tokens.color[key]!.dropFirst(), radix: 16)!
    return Color(
      red: Double((value >> 16) & 255) / 255, green: Double((value >> 8) & 255) / 255,
      blue: Double(value & 255) / 255)
  }
  static let bg = color("background"), panel = color("panel"), surface = color("surface"),
    border = color("border"), text = color("text"), secondary = color("secondary"),
    muted = color("muted"), mint = color("accent"), danger = color("danger")
  static let radius = tokens.radius["panel"]!, inset = tokens.space["large"]!
}
struct Artwork: View {
  let name: String
  var body: some View {
    if let url = Bundle.main.url(forResource: name, withExtension: "png", subdirectory: "assets"),
      let image = UIImage(contentsOfFile: url.path)
    {
      Image(uiImage: image).resizable().scaledToFit().accessibilityHidden(true)
    } else {
      Image(systemName: "person.crop.circle.fill").resizable().scaledToFit().foregroundStyle(
        Theme.muted
      ).accessibilityHidden(true)
    }
  }
}
struct Portrait: View {
  let step: LearningStep
  var size: CGFloat = 80
  var body: some View {
    Artwork(
      name: ["daniel", "leyla", "mara", "jonas", "eva"].contains(step.portraitKey)
        ? step.portraitKey : "neutral"
    ).frame(width: size, height: size).clipShape(Circle())
  }
}
struct ActionButton: View {
  let title: String
  var icon: String? = nil
  var primary = true
  let action: () -> Void
  @Environment(\.isEnabled) private var enabled
  var body: some View {
    Button(action: action) {
      HStack {
        if let icon { Image(systemName: icon) }
        Text(title).fontWeight(.semibold)
      }.frame(maxWidth: .infinity).padding(.vertical, 15)
    }
    .buttonStyle(.plain).background(primary ? Theme.color("primary") : Color.clear, in: Capsule())
    .overlay(Capsule().stroke(Theme.border)).foregroundStyle(Theme.text).opacity(enabled ? 1 : 0.48)
  }
}
extension View {
  func panel() -> some View {
    padding(18).frame(maxWidth: .infinity, alignment: .leading).background(
      Theme.panel, in: RoundedRectangle(cornerRadius: Theme.radius))
  }
}
struct Problem: View {
  let text: String
  var body: some View {
    if !text.isEmpty {
      Text(text).font(.callout).foregroundStyle(Theme.secondary).frame(
        maxWidth: .infinity, alignment: .leading
      ).accessibilityLabel("Notice. " + text)
    }
  }
}
