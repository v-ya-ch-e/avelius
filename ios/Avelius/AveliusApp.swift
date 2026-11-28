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
  var body: some View {
    ZStack {
      Theme.bg.ignoresSafeArea()
      if session.api == nil {
        AccessView()
      } else {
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
    }.foregroundStyle(Theme.text).tint(Theme.mint)
      .task(id: phase == .active && session.api != nil) {
        guard phase == .active, session.api != nil else { return }
        while !Task.isCancelled {
          await session.flushEnds()
          do { try await Task.sleep(for: .seconds(3)) } catch { return }
        }
      }
  }
}
struct AccessView: View {
  @EnvironmentObject private var session: Session
  @AppStorage("origin") private var origin = ""
  @State private var token = ""
  @State private var error = ""
  @State private var saving = false
  var body: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 22) {
        Artwork(name: "wordmark").frame(width: 120, height: 24)
        Text("Learner access").font(.largeTitle.bold())
        Text("Connect to your practice workspace.").foregroundStyle(Theme.secondary)
        VStack(alignment: .leading) {
          Text("API origin")
          TextField("https://your-host", text: $origin).keyboardType(.URL).textContentType(.URL)
            .textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(
              .roundedBorder)
        }
        VStack(alignment: .leading) {
          Text("Learner access token")
          SecureField("Access token", text: $token).textFieldStyle(.roundedBorder)
        }
        Problem(text: error)
        ActionButton(title: saving ? "Connecting…" : "Open learning path") {
          Task {
            saving = true
            defer { saving = false }
            do { try await session.authorize(origin: origin, token: token) } catch {
              self.error = error.localizedDescription
            }
          }
        }.disabled(saving || token.isEmpty || origin.isEmpty)
      }.padding(Theme.inset).padding(.top, 40)
    }
  }
}
struct BackControl: View {
  let action: () -> Void
  var body: some View {
    Button(action: action) {
      Image(systemName: "chevron.left").font(.title3.weight(.medium)).frame(width: 44, height: 44)
        .background(Theme.surface, in: Circle())
    }.buttonStyle(.plain).accessibilityLabel("Back to learning path")
  }
}
struct CompletionView: View {
  @EnvironmentObject private var session: Session
  let encounter: Encounter
  var body: some View {
    VStack(spacing: 20) {
      Spacer()
      Image(systemName: "checkmark.circle").font(.system(size: 60)).foregroundStyle(Theme.mint)
      Text(encounter.isReplay ? "Replay complete" : "Practice complete").font(.largeTitle.bold())
      Text(encounter.moment?.title ?? encounter.step.title).font(.title3)
      if let moment = encounter.moment { Text(clockText(moment.atMs)).foregroundStyle(Theme.muted) }
      Problem(text: session.notice)
      if !encounter.isReplay {
        Button("View call summary") { session.destination = .review(encounter) }
      }
      Spacer()
      ActionButton(title: "Try again") {
        if let parent = encounter.parent, let moment = encounter.moment {
          let original = Encounter(id: parent, version: encounter.version, step: encounter.step)
          session.start(
            encounter.step, parent: original, moment: moment, revision: encounter.parentRevision)
        } else {
          session.brief(encounter.step)
        }
      }.disabled(session.busy)
      ActionButton(
        title: encounter.isReplay ? "Back to call summary" : "Back to learning path", primary: false
      ) { if encounter.isReplay { session.original(encounter) } else { session.learn() } }
    }.padding(Theme.inset)
  }
}
