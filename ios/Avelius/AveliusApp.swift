import SwiftUI

@main struct AveliusApp: App {
  @StateObject private var session = Session()
  @AppStorage("learnerAppearance") private var appearance = LearnerAppearance.dark
  var body: some Scene {
    WindowGroup {
      Root(appearance: $appearance)
        .environmentObject(session)
        .preferredColorScheme(appearance.colorScheme)
    }
  }
}
struct Root: View {
  @Binding var appearance: LearnerAppearance
  @EnvironmentObject private var session: Session
  @Environment(\.scenePhase) private var phase
  private var call: Encounter? {
    if case .call(let encounter) = session.destination { return encounter }
    return nil
  }
  var body: some View {
    ZStack {
      NavigationStack(path: Binding(get: { session.pages }, set: { session.pop(to: $0) })) {
        LearnView(appearance: $appearance)
          .background(Theme.bg.ignoresSafeArea())
          .toolbar(.hidden, for: .navigationBar)
          .navigationDestination(for: LearnerPage.self) { page in
            Group {
              switch page {
              case .brief(let id):
                if let step = session.course?.steps.first(where: { $0.id == id }) {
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
#if DEBUG
    .task {
      guard ProcessInfo.processInfo.arguments.contains("--import-learner-credential") else { return }
      let file = FileManager.default.temporaryDirectory.appendingPathComponent("learner.jwt")
      guard FileManager.default.fileExists(atPath: file.path) else { return }
      do {
        let token = try String(contentsOf: file, encoding: .utf8)
        try FileManager.default.removeItem(at: file)
        try await session.connectLearner(token: token, pathID: "")
      } catch {
        session.notice = "Could not connect the learner account. " + error.localizedDescription
      }
    }
#endif
    .task(id: phase == .active && session.shouldRefreshPath ? session.api.storageScope : nil) {
      guard phase == .active, session.shouldRefreshPath else { return }
      await pollVisible(
        { try await session.refresh() },
        failed: {
          if !session.showingPreview { session.courseError = $0.localizedDescription }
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
