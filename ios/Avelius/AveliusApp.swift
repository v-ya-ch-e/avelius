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
    case .complete(let e): return "complete-" + e.id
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
        case .complete(let encounter): CompletionView(encounter: encounter)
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
struct CompletionView: View {
  @EnvironmentObject private var session: Session
  let encounter: Encounter
  var body: some View {
    VStack(alignment: .leading, spacing: 10) {
      ScrollView {
        VStack(alignment: .leading, spacing: 26) {
          Text(encounter.isReplay ? "Replay complete" : "Practice complete").font(
            .largeTitle.bold())
          if let moment = encounter.moment {
            VStack(alignment: .leading, spacing: 16) {
              Text(clockText(moment.atMs)).font(.subheadline.weight(.semibold)).foregroundStyle(
                Theme.mint)
              Text(moment.title).font(.title2.bold())
              Divider()
              Text(
                "Try a different response from this point, or return to your original call summary."
              ).foregroundStyle(Theme.secondary)
            }.panel()
          } else {
            HStack(alignment: .top, spacing: 16) {
              Portrait(step: encounter.step, size: 56)
              VStack(alignment: .leading, spacing: 8) {
                Text(encounter.step.patientName).font(.title3.bold())
                Text(encounter.step.title).foregroundStyle(Theme.secondary)
              }
            }.panel()
            Button("View call summary") { session.destination = .review(encounter) }.buttonStyle(
              CompactGlassButton())
          }
          if encounter.isPreview {
            Text("Sample completion").font(.footnote).foregroundStyle(Theme.mint)
          }
          Problem(text: session.notice)
        }.frame(maxWidth: .infinity, alignment: .leading).padding(.top, 48)
      }
      ActionButton(title: "Try again") {
        if let parent = encounter.parent, let moment = encounter.moment {
          let original = Encounter(
            id: parent, version: encounter.version, step: encounter.step,
            isPreview: encounter.isPreview)
          session.start(
            encounter.step, parent: original, moment: moment, revision: encounter.parentRevision)
        } else {
          if encounter.isPreview && !session.showingPreview {
            session.learn()
          } else {
            session.brief(encounter.step)
          }
        }
      }.disabled(session.busy)
      ActionButton(
        title: encounter.isReplay ? "Back to call summary" : "Back to learning path", primary: false
      ) { if encounter.isReplay { session.original(encounter) } else { session.learn() } }
    }.padding(Theme.inset)
  }
}
