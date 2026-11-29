import ImageIO
import SwiftUI

enum LearnerAppearance: String {
  case light, dark

  var colorScheme: ColorScheme { self == .light ? .light : .dark }
}

private struct DesignTokens: Decodable {
  let color, learnerLightColor: [String: String]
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
    let dark = rgb(tokens.color[key]!)
    let light = tokens.learnerLightColor[key].map(rgb) ?? dark
    return Color(uiColor: UIColor { $0.userInterfaceStyle == .light ? light : dark })
  }
  private static func rgb(_ hex: String) -> UIColor {
    let value = UInt32(hex.dropFirst(), radix: 16)!
    return UIColor(
      red: Double((value >> 16) & 255) / 255, green: Double((value >> 8) & 255) / 255,
      blue: Double(value & 255) / 255, alpha: 1)
  }
  static let bg = color("background"), panel = color("panel"), surface = color("surface"),
    border = color("border"), text = color("text"), secondary = color("secondary"),
    muted = color("muted"), mint = color("accent"), danger = color("danger")
  static let wordmark = color("wordmark")
  static let exam = color("assessmentLavender")
  static let disabledOpacity = 0.38
  static let sheetTitle = Font.headline.weight(.semibold)
  static let radius = tokens.radius["panel"]!, inputRadius = tokens.radius["row"]!, inset = tokens.space["large"]!
}
struct Artwork: View {
  private let url: URL?
  private let templated: Bool
  private static let images = NSCache<NSURL, UIImage>()

  init(name: String, templated: Bool = false) {
    self.init(url: Bundle.main.url(forResource: name, withExtension: "png", subdirectory: "assets"),
              templated: templated)
  }

  init(url: URL?, templated: Bool = false) {
    self.url = url
    self.templated = templated
  }

  private var image: UIImage? {
    guard let url else { return nil }
    if let existing = Self.images.object(forKey: url as NSURL) { return existing }
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
      let pixels = CGImageSourceCreateImageAtIndex(source, 0, nil) else { return nil }
    let image = UIImage(cgImage: pixels)
    Self.images.setObject(image, forKey: url as NSURL)
    return image
  }
  var body: some View {
    if let image {
      Image(uiImage: image).renderingMode(templated ? .template : .original)
        .resizable().scaledToFit().accessibilityHidden(true)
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
  var concealIdentity = false
  var body: some View {
    if concealIdentity {
      Image(systemName: "person.fill.questionmark")
        .font(.system(size: size * 0.42, weight: .medium)).foregroundStyle(Theme.secondary)
        .frame(width: size, height: size).background(Theme.surface, in: Circle())
        .accessibilityHidden(true)
    } else {
      Artwork(url: LearnerPortraitAssets.url(for: step.portraitKey))
        .frame(width: size, height: size).clipShape(Circle())
    }
  }
}
/// Keep the shared controls available on devices running the original iOS 17 target.
private struct GlassSurface<S: Shape>: ViewModifier {
  let shape: S
  let tint: Color?
  let interactive: Bool
  @Environment(\.accessibilityReduceTransparency) private var opaque
  @ViewBuilder func body(content: Content) -> some View {
    if opaque {
      content.background(tint ?? Theme.surface, in: shape).background(Theme.surface, in: shape)
        .overlay { shape.strokeBorderFallback(tint ?? Theme.border) }
    } else if #available(iOS 26, *) {
      content.glassEffect(.regular.tint(tint).interactive(interactive), in: shape)
    } else {
      content.background(.regularMaterial, in: shape)
        .background(shape.fill(tint ?? Theme.surface))
        .overlay { shape.strokeBorderFallback(Theme.border) }
    }
  }
}
extension Shape {
  fileprivate func strokeBorderFallback(_ color: Color) -> some View {
    stroke(color.opacity(0.65), lineWidth: 1).allowsHitTesting(false)
  }
}
extension View {
  func learnerGlass<S: Shape>(in shape: S, tint: Color? = nil, interactive: Bool = false)
    -> some View
  {
    modifier(GlassSurface(shape: shape, tint: tint, interactive: interactive))
  }
  func panel(fill: Color = Theme.panel, inset: CGFloat = 18) -> some View {
    padding(inset).frame(maxWidth: .infinity, alignment: .leading)
      .learnerGlass(
        in: RoundedRectangle(cornerRadius: Theme.radius), tint: fill
      )
      .background(fill, in: RoundedRectangle(cornerRadius: Theme.radius))
      .overlay {
        RoundedRectangle(cornerRadius: Theme.radius).strokeBorder(
          Theme.border.opacity(0.8), lineWidth: 1
        ).allowsHitTesting(false)
      }
  }
}

struct LearnerInput<Content: View>: View {
  @Environment(\.isEnabled) private var enabled
  @Environment(\.colorSchemeContrast) private var contrast
  let title: String
  let isFocused: Bool
  let focus: () -> Void
  @ViewBuilder var content: Content

  var body: some View {
    let shape = RoundedRectangle(cornerRadius: Theme.inputRadius)
    let border = contrast == .increased ? Theme.secondary : Theme.border
    VStack(alignment: .leading, spacing: 6) {
      Text(title)
        .font(.subheadline.weight(.semibold))
        .foregroundStyle(Theme.secondary)
        .accessibilityHidden(true)
      content
        .textFieldStyle(.plain)
        .font(.body)
        .foregroundStyle(Theme.text)
        .multilineTextAlignment(.leading)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.leading, 14)
        .padding(.trailing, 8)
        .padding(.vertical, 4)
        .frame(minHeight: 52)
        .background {
          shape.fill(Theme.surface)
            .contentShape(shape)
            .onTapGesture(perform: focus)
            .accessibilityHidden(true)
        }
        .overlay {
          shape.strokeBorder(isFocused ? Theme.mint : border, lineWidth: isFocused ? 1.5 : 1)
            .allowsHitTesting(false)
        }
    }
    .opacity(enabled ? 1 : 0.65)
  }
}

private struct SheetHeights: PreferenceKey {
  static let defaultValue: [Int: CGFloat] = [:]
  static func reduce(value: inout [Int: CGFloat], nextValue: () -> [Int: CGFloat]) {
    value.merge(nextValue()) { _, new in new }
  }
}

/// A single detent follows the intrinsic height. UIKit caps it at the available
/// screen height, where the middle section can scroll between the pinned controls.
struct FittedSheet<Header: View, Content: View, Footer: View>: View {
  @ViewBuilder var header: Header
  @ViewBuilder var content: Content
  @ViewBuilder var footer: Footer
  @State private var height: CGFloat = 320
  @State private var headerHeight: CGFloat = 56

  var body: some View {
    VStack(alignment: .leading, spacing: 0) {
      ScrollView {
        measured(content, slot: 1).padding(.top, headerHeight)
      }
      .scrollBounceBehavior(.basedOnSize).scrollDismissesKeyboard(.interactively)
      .overlay(alignment: .top) {
        measured(header, slot: 0)
          .background {
            LinearGradient(stops: [
              .init(color: Theme.panel.opacity(0.98), location: 0),
              .init(color: Theme.panel.opacity(0.93), location: 0.55),
              .init(color: Theme.panel.opacity(0), location: 1)
            ], startPoint: .top, endPoint: .bottom)
              .padding(.bottom, -14).allowsHitTesting(false)
          }
      }
      measured(footer, slot: 2)
    }
    .onPreferenceChange(SheetHeights.self) { parts in
      if let header = parts[0], header > 0 { headerHeight = ceil(header) }
      let next = ceil(parts.values.reduce(0, +))
      if next > 0 && next != height { height = next }
    }
    .presentationDetents([.height(height)])
    .presentationBackground(Theme.panel)
    .presentationDragIndicator(.visible)
    .presentationContentInteraction(.scrolls)
  }

  private func measured<V: View>(_ view: V, slot: Int) -> some View {
    view.frame(maxWidth: .infinity, alignment: .leading)
      .fixedSize(horizontal: false, vertical: true)
      .background {
        GeometryReader { geometry in
          Color.clear.preference(key: SheetHeights.self, value: [slot: geometry.size.height])
        }
      }
  }
}

struct IconControl: View {
  @Environment(\.isEnabled) private var enabled
  let symbol: String
  let label: String
  let action: () -> Void
  var body: some View {
    Button(action: action) {
      Image(systemName: symbol).font(.system(size: 17, weight: .semibold))
        .frame(width: 44, height: 44).contentShape(Circle())
        .learnerGlass(in: Circle(), interactive: true)
    }.buttonStyle(.plain).opacity(enabled ? 1 : Theme.disabledOpacity).accessibilityLabel(label)
  }
}
struct SheetClose: View {
  let action: () -> Void
  var body: some View { IconControl(symbol: "xmark", label: "Close", action: action) }
}
struct CompactGlassButton: ButtonStyle {
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  func makeBody(configuration: Configuration) -> some View {
    configuration.label.font(.subheadline.weight(.semibold))
      .padding(.horizontal, 16).frame(minHeight: 44)
      .learnerGlass(in: Capsule(), interactive: true)
      .scaleEffect(configuration.isPressed && !reduceMotion ? 0.97 : 1)
      .animation(reduceMotion ? nil : .snappy(duration: 0.18), value: configuration.isPressed)
  }
}
struct PathPress: ButtonStyle {
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  func makeBody(configuration: Configuration) -> some View {
    configuration.label.scaleEffect(configuration.isPressed && !reduceMotion ? 0.97 : 1)
      .opacity(configuration.isPressed ? 0.85 : 1)
      .animation(reduceMotion ? nil : .snappy(duration: 0.18), value: configuration.isPressed)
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
      HStack(spacing: 9) {
        if let icon { Image(systemName: icon) }
        Text(title).fontWeight(.semibold)
      }.frame(maxWidth: .infinity).padding(.vertical, 15).contentShape(Capsule())
        .learnerGlass(
          in: Capsule(), tint: primary ? Theme.color("primary").opacity(0.82) : nil,
          interactive: true)
    }.buttonStyle(.plain).foregroundStyle(Theme.text).opacity(enabled ? 1 : Theme.disabledOpacity)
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
