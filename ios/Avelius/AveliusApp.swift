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
  private var call: Encounter? {
    if case .call(let encounter) = session.destination { return encounter }
    return nil
  }
  var body: some View {
    ZStack {
      NavigationStack(path: Binding(get: { session.pages }, set: { session.pop(to: $0) })) {
        LearnView()
          .background(Theme.bg.ignoresSafeArea())
          .toolbar(.hidden, for: .navigationBar)
          .navigationDestination(for: LearnerPage.self) { page in
            Group {
              switch page {
              case .brief(let id):
                if let step = session.path?.steps.first(where: { $0.id == id }) {
                  BriefView(step: step)
                }
              case .review(let encounter):
                ReviewView(encounter: encounter)
              }
            }
            .background(Theme.bg.ignoresSafeArea())
            .navigationBarTitleDisplayMode(.inline)
            .toolbarRole(.editor)
            .toolbar(.visible, for: .navigationBar)
          }
      }
      .accessibilityHidden(call != nil)
      .allowsHitTesting(call == nil)
      if let call {
        CallView(encounter: call, voice: session.voice)
          .id(call.id)
          .background(Theme.bg.ignoresSafeArea())
          .accessibilityAddTraits(.isModal)
      }
    }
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
