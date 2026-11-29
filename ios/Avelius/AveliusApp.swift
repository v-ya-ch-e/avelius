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
  @State private var sample = false
  @State private var selectedBrief: LearningStep?
  @State private var dismissingBriefForInvite = false
  @State private var accountPresented = false
  @State private var accountPage: LearnerAccountPage = .profile
  @State private var pendingInvite: LearnerAccountPage?

  private var call: Encounter? {
    if case .call(let encounter) = session.destination { return encounter }
    return nil
  }

  private var showsLearn: Bool {
    switch session.accountState {
    case .signedIn, .legacy: true
    case .signedOut: sample
    case .expired, .restoring, .restoreFailed: false
    }
  }

  var body: some View {
    ZStack {
      NavigationStack(path: Binding(
        get: { showsLearn ? session.pages : [] },
        set: { if showsLearn { session.pop(to: $0) } }
      )) {
        Group {
          if showsLearn {
            LearnView(
              appearance: $appearance, selectedBrief: $selectedBrief, openAccount: openAccount,
              briefDismissed: {
                dismissingBriefForInvite = false
                presentInviteIfReady()
              })
          } else {
            LearnerWelcome(appearance: $appearance, open: openAccount, trySample: { sample = true })
          }
        }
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
      .accessibilityHidden(call != nil || accountPresented)
      .allowsHitTesting(call == nil)
      if let call {
        CallView(encounter: call, voice: session.voice)
          .id(call.id)
          .background(Theme.bg.ignoresSafeArea())
          .accessibilityAddTraits(.isModal)
      }
    }
    .foregroundStyle(Theme.text).tint(Theme.mint)
    .sheet(isPresented: $accountPresented, onDismiss: {
      if !accountPresented { accountPage = .profile }
    }) {
      LearnerAccountSheet(appearance: $appearance, page: $accountPage) { accountPresented = false }
    }
    .onOpenURL(perform: receiveInvite)
    .onChange(of: call != nil) { _, _ in presentInviteIfReady() }
    .onChange(of: session.busy) { _, _ in presentInviteIfReady() }
    .onChange(of: session.accountState) { _, state in
      if state != .signedOut { sample = false }
      if !showsLearn {
        selectedBrief = nil
        dismissingBriefForInvite = false
        presentInviteIfReady()
      }
    }
    .task(id: phase) {
      guard phase == .active else { return }
      await session.restoreLearner()
    }
#if DEBUG
    .task {
      guard ProcessInfo.processInfo.arguments.contains("--import-learner-credential") else { return }
      let file = FileManager.default.temporaryDirectory.appendingPathComponent("learner.jwt")
      guard FileManager.default.fileExists(atPath: file.path) else { return }
      do {
        let token = try String(contentsOf: file, encoding: .utf8)
        try FileManager.default.removeItem(at: file)
        try await session.connectLearner(token: token)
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

  private func openAccount(_ page: LearnerAccountPage) {
    accountPage = page
    accountPresented = true
  }

  private func receiveInvite(_ url: URL) {
    guard LearnerInviteCode.isJoinURL(url) else { return }
    let code = LearnerInviteCode(url: url)
    if let code, accountPresented && accountPage.inviteCode == code { return }
    pendingInvite = .invite(code, invalidLink: code == nil)
    presentInviteIfReady()
  }

  private func presentInviteIfReady() {
    guard let pendingInvite, call == nil, !session.busy, !dismissingBriefForInvite else { return }
    if selectedBrief != nil {
      dismissingBriefForInvite = true
      selectedBrief = nil
      return
    }
    self.pendingInvite = nil
    openAccount(pendingInvite)
  }
}
