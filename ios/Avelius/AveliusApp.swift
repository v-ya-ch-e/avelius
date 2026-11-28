import SwiftUI

@main struct AveliusApp: App {
  @StateObject private var session = Session()
  var body: some Scene {
    WindowGroup { Root().environmentObject(session).preferredColorScheme(.dark) }
  }
}
struct Root: View {
  @EnvironmentObject private var session: Session
  @Environment(\.scenePhase) private var phase
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  private var screenID: String {
    switch session.destination {
    case .learn: return "learn"
    case .brief(let id): return "brief-" + id
    case .call(let e): return "call-" + e.id
    case .review(let e): return "review-" + e.id
    }
  }
  var body: some View {
    ZStack {
      Theme.bg.ignoresSafeArea()
      Group {
        switch session.destination {
        case .learn: LearnView()
        case .brief(let id):
          if let step = session.path?.steps.first(where: { $0.id == id }) {
            BriefView(step: step)
          } else {
            LearnView()
          }
        case .call(let encounter):
          CallView(encounter: encounter, voice: session.voice).id(encounter.id)
        case .review(let encounter): ReviewView(encounter: encounter).id(encounter.id)
        }
      }
      .id(screenID)
      .transition(
        reduceMotion
          ? .opacity : .opacity.combined(with: .offset(x: screenID == "learn" ? -18 : 18)))

    }.animation(reduceMotion ? .easeOut(duration: 0.12) : .smooth(duration: 0.30), value: screenID)
      .foregroundStyle(Theme.text).tint(Theme.mint)
      .task(id: phase == .active && session.shouldRefreshPath) {
        guard phase == .active, session.shouldRefreshPath else { return }
        await pollVisible(
          { try await session.refresh() },
          failed: {
            if !session.showingPreview { session.pathError = $0.localizedDescription }
          })
      }
      .task(id: phase) {
        guard phase == .active else { return }
        while !Task.isCancelled {
          await session.flushEnds()
          do { try await Task.sleep(for: .seconds(3)) } catch { return }
        }
      }
  }
}
struct BackControl: View {
  let action: () -> Void
  var body: some View {
    IconControl(symbol: "chevron.left", label: "Back to learning path", action: action)
  }
}
