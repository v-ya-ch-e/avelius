import AVFAudio
import SwiftUI

struct LearnView: View {
  @EnvironmentObject var session: Session
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @State private var accessMenu = false
  @State private var selectedBrief: LearningStep?
  @State private var previewVersion = ""
  var body: some View {
    VStack(spacing: 0) {
      HStack(spacing: 10) {
        Artwork(name: "wordmark").frame(width: 120, height: 20)
          .padding(.horizontal, 12).frame(height: 44)
          .learnerGlass(in: Capsule(), tint: Theme.panel.opacity(0.55))
          .accessibilityElement(children: .ignore).accessibilityLabel("Avelios")
        Spacer()
        Button {
          accessMenu = true
        } label: {
          Group {
            if session.showingPreview {
              Text("MS").font(.headline)
            } else {
              Image(systemName: "person.fill")
            }
          }.frame(width: 44, height: 44).learnerGlass(
            in: Circle(), tint: Theme.border, interactive: true)
        }.buttonStyle(.plain).accessibilityLabel("Learner account")
      }.padding(.horizontal, 12).padding(.vertical, 9)
        .background {
          LinearGradient(
            colors: [Theme.bg, Theme.bg.opacity(0.68), .clear], startPoint: .top, endPoint: .bottom)
        }
        .zIndex(1)
      ScrollView {
        VStack(alignment: .leading, spacing: 0) {
          Problem(text: session.pathError)
          Problem(text: session.notice)
          if let path = session.path, !path.steps.isEmpty {
            ForEach(Array(path.steps.enumerated()), id: \.element.id) { index, step in
              PathRow(
                step: step, left: index.isMultiple(of: 2)
              ) {
                if step.briefPresentation == "sheet"
                  || (step.briefPresentation == nil && step.status != "current" && !step.isExam)
                {
                  previewVersion = path.versionId
                  selectedBrief = step
                } else {
                  session.brief(step)
                }
              }
              if index + 1 < path.steps.count {
                PathConnection(
                  left: index.isMultiple(of: 2), completed: step.status == "completed",
                  illustration: index == 0
                    ? "path-waiting-room"
                    : index == 2 ? "path-notebook" : index == 3 ? "path-phone" : nil)
              }
            }
          } else if session.loaded {
            Text("Your practice will appear here when it is ready.").padding(.vertical, 50)
              .foregroundStyle(Theme.secondary)
          } else if session.notice.isEmpty {
            ProgressView("Loading learning path").padding(.vertical, 50)
          }
        }.padding(.horizontal, Theme.inset).padding(.top, 8).padding(.bottom, Theme.inset)
      }.scrollClipDisabled()
      if let path = session.path, !path.steps.isEmpty {
        let completed = path.steps.filter { $0.status == "completed" }.count
        VStack(alignment: .leading, spacing: 10) {
          Text("\(completed) of \(path.steps.count) cases complete").font(
            .subheadline.weight(.semibold))
          HStack(spacing: 5) {
            ForEach(path.steps) { step in
              Capsule().fill(step.status == "completed" ? Theme.mint : Theme.border).frame(
                height: 5)
            }
          }.accessibilityHidden(true)
        }.padding(.horizontal, 16).padding(.vertical, 12)
          .learnerGlass(in: RoundedRectangle(cornerRadius: Theme.radius), tint: Theme.panel)
          .padding(.horizontal, Theme.inset).padding(.vertical, 6)
          .background {
            LinearGradient(
              colors: [.clear, Theme.bg.opacity(0.92), Theme.bg], startPoint: .top,
              endPoint: .bottom)
          }
          .accessibilityElement(children: .combine).accessibilityIdentifier("path-progress")
      }
    }.clipped()
      .animation(reduceMotion ? nil : .smooth(duration: 0.28), value: session.path)
      .onChange(of: session.showingPreview) { wasPreview, nowPreview in
        if wasPreview, !nowPreview, let selectedBrief {
          self.selectedBrief = session.publishedMatch(for: selectedBrief)
        }
      }
      .sheet(item: $selectedBrief) { initial in
        if let step = session.path?.steps.first(where: { $0.id == initial.id })
          ?? (!session.showingPreview ? session.publishedMatch(for: initial) : nil)
        {
          CaseBriefSheet(
            step: step, sample: session.showingPreview,
            updated: previewVersion != session.path?.versionId, close: { selectedBrief = nil },
            lastAttempt: {
              selectedBrief = nil
              session.openLastAttempt(step)
            },
            start: {
              if previewVersion != session.path?.versionId {
                previewVersion = session.path?.versionId ?? ""
                return
              }
              selectedBrief = nil
              if session.showingPreview
                || (UserDefaults.standard.bool(forKey: "transcriptionAcknowledged")
                  && AVAudioApplication.shared.recordPermission == .granted)
              {
                session.start(step, expectedVersion: previewVersion)
              } else {
                session.brief(step)
              }
            })
        } else {
          Text("This step changed.").onAppear { selectedBrief = nil }
        }
      }
      .sheet(isPresented: $accessMenu) {
        FittedSheet {
          VStack(alignment: .leading, spacing: 14) {
            HStack {
              Text("Learner workspace").font(.title2.bold())
              Spacer()
              SheetClose { accessMenu = false }
            }
            Label("Single-user demo on doubleu.team", systemImage: "person.crop.circle")
              .foregroundStyle(Theme.secondary)
            if session.showingPreview {
              Text("This sample path updates automatically when a learning path is published.")
                .font(
                  .callout
                ).foregroundStyle(Theme.secondary)
            }
          }.padding(Theme.inset)
        }
      }
  }
}
/// Keep the action visible while a long brief or enlarged text scrolls.
struct CaseBriefSheet: View {
  let step: LearningStep
  let sample, updated: Bool
  let close, lastAttempt, start: () -> Void
  var body: some View {
    FittedSheet {
      HStack {
        Text("Case brief").font(.title2.bold())
        Spacer()
        SheetClose(action: close)
      }.padding(.horizontal, 16).padding(.top, 16).padding(.bottom, 6)
    } content: {
      VStack(alignment: .leading, spacing: 20) {
        VStack(alignment: .leading, spacing: 14) {
          HStack(spacing: 14) {
            Portrait(step: step, size: 72)
            VStack(alignment: .leading, spacing: 5) {
              Text(step.patientName).font(.title3.bold())
              Text(step.patientSubtitle).font(.subheadline).foregroundStyle(Theme.secondary)
            }
          }
          Text(step.title).padding(.top, 8).font(.title2.bold()).fixedSize(
            horizontal: false, vertical: true)
          Text(step.brief).foregroundStyle(Theme.secondary)
          Label("\(step.estimatedMinutes) min", systemImage: "clock")
            .font(.caption.weight(.semibold)).padding(.vertical, 5).padding(.horizontal, 9)
            .background(Theme.surface, in: RoundedRectangle(cornerRadius: 8))
        }.panel(fill: Theme.bg)
        if !step.isExam && !step.objectives.isEmpty { BriefGoals(goals: step.objectives) }
        if step.latestAttemptId != nil {
          Button("View last attempt", action: lastAttempt).buttonStyle(CompactGlassButton())
        }
        if updated {
          Text("This brief has been updated. Review the changes before starting.").font(.callout)
            .foregroundStyle(Theme.mint)
        }
      }.padding(.horizontal, 16).padding(.vertical, 12).frame(
        maxWidth: .infinity, alignment: .leading)
    } footer: {
      ActionButton(
        title: updated
          ? "Use updated brief"
          : sample ? "Preview call" : step.canStart ? "Start case" : "Upcoming",
        icon: updated ? "arrow.clockwise" : "phone.fill", action: start
      )
      .disabled(!step.canStart && !updated).padding(.horizontal, 16).padding(.vertical, 10)
    }
  }
}
private struct BriefGoals: View {
  let goals: [String]
  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      Text("Practice goals").font(.headline)
      ForEach(Array(goals.enumerated()), id: \.offset) { _, goal in
        HStack(alignment: .firstTextBaseline, spacing: 10) {
          Image(systemName: "checkmark.circle").foregroundStyle(Theme.mint).accessibilityHidden(
            true)
          Text(goal).fixedSize(horizontal: false, vertical: true)
        }
      }
    }.frame(maxWidth: .infinity, alignment: .leading)
  }
}
private struct PathRow: View {
  let step: LearningStep, left: Bool, open: () -> Void
  private var completed: Bool { step.status == "completed" }
  private var current: Bool { step.status == "current" }
  private var status: String {
    if completed { return "Completed" }
    if step.latestAttemptId != nil { return "Tried" }
    return current ? "Up next" : "Upcoming"
  }
  var body: some View {
    Button(action: open) {
      HStack(spacing: 12) {
        if left { avatar }
        VStack(alignment: left ? .leading : .trailing, spacing: 4) {
          Text(
            (step.isExam ? "Exam · " : "") + status + " · " + String(step.estimatedMinutes) + " min"
          )
          .font(.caption.weight(.semibold)).foregroundStyle(
            current || completed ? Theme.mint : Theme.muted)
          Text(step.patientName).font(.title3.bold())
          Text(step.title).font(.subheadline).foregroundStyle(Theme.secondary)
        }
        .multilineTextAlignment(left ? .leading : .trailing)
        .fixedSize(horizontal: false, vertical: true)
        .frame(maxWidth: .infinity, alignment: left ? .leading : .trailing)
        if !left { avatar }
      }
      .padding(12).frame(minHeight: 100)
      .background(
        current ? Theme.mint.opacity(0.09) : Theme.panel,
        in: RoundedRectangle(cornerRadius: Theme.radius)
      )
      .overlay {
        RoundedRectangle(cornerRadius: Theme.radius).strokeBorder(
          current ? Theme.mint.opacity(0.76) : Theme.border,
          lineWidth: current ? 2 : 1)
      }
      .contentShape(RoundedRectangle(cornerRadius: Theme.radius))
    }
    .buttonStyle(PathPress())
    .accessibilityElement(children: .combine)
  }
  private var avatar: some View {
    Portrait(step: step, size: 64).padding(3).background(Theme.bg, in: Circle())
      .overlay {
        Circle().strokeBorder(completed || current ? Theme.mint : Theme.border, lineWidth: 2)
      }
      .overlay(alignment: .bottomTrailing) {
        if completed || current {
          Image(systemName: completed ? "checkmark" : "play.fill").font(
            .system(size: 9, weight: .bold)
          )
          .foregroundStyle(Theme.bg).frame(width: 20, height: 20).background(
            Theme.mint, in: Circle()
          )
          .accessibilityHidden(true)
        }
      }
  }
}

private struct PathConnection: View {
  let left: Bool, completed: Bool
  let illustration: String?
  var body: some View {
    GeometryReader { geometry in
      let width = geometry.size.width
      let height = geometry.size.height
      let start = left ? 47 : width - 47
      let end = width - start
      Path { path in
        path.move(to: CGPoint(x: start, y: 0))
        path.addCurve(
          to: CGPoint(x: end, y: height),
          control1: CGPoint(x: start, y: height * 0.64),
          control2: CGPoint(x: end, y: height * 0.36))
      }.stroke(
        completed ? Theme.mint.opacity(0.56) : Theme.border,
        style: StrokeStyle(lineWidth: 3, lineCap: .round))
      if let illustration {
        Artwork(name: illustration).frame(width: 92, height: height - 6)
          .position(x: left ? width - 53 : 53, y: height * 0.5)
      }
    }
    .frame(height: illustration == nil ? 36 : 76)
    .allowsHitTesting(false).accessibilityHidden(true)
  }
}
struct BriefView: View {
  @EnvironmentObject var session: Session
  let step: LearningStep
  @State private var permission = false
  @AppStorage("transcriptionAcknowledged") private var acknowledged = false
  var body: some View {
    VStack(spacing: 0) {
      ScrollView {
        VStack(alignment: .leading, spacing: 24) {
          BackControl { session.learn() }.disabled(session.busy)
          Text("Before the call").font(.largeTitle.bold())
          VStack(alignment: .leading, spacing: 16) {
            Label(step.topic, systemImage: "graduationcap").font(
              .caption.weight(.semibold)
            ).foregroundStyle(Theme.secondary)
            Text(step.title).font(.title2.weight(.semibold))
            HStack {
              Portrait(step: step, size: 56)
              VStack(alignment: .leading, spacing: 4) {
                Text(step.patientName).font(.headline)
                Text(step.patientSubtitle).font(.caption)
                  .foregroundStyle(Theme.secondary)
              }
            }
            Text(step.brief).foregroundStyle(Theme.secondary)
            Label("About " + String(step.estimatedMinutes) + " min", systemImage: "clock").font(
              .subheadline
            ).foregroundStyle(Theme.muted)
          }.panel().padding(.top, 4)
          if !step.isExam && !step.objectives.isEmpty {
            Text("Your objectives").font(.title2.bold())
            ForEach(Array(step.objectives.enumerated()), id: \.offset) { _, label in
              HStack(alignment: .firstTextBaseline, spacing: 12) {
                Image(systemName: "checkmark.circle").foregroundStyle(Theme.mint)
                Text(label).foregroundStyle(Theme.secondary)
              }
            }
          }
          if step.latestAttemptId != nil {
            Button("View last attempt") { session.openLastAttempt(step) }
              .buttonStyle(CompactGlassButton())
          }
          Problem(text: session.notice)
          Problem(text: session.pathError)
          if !session.showingPreview && AVAudioApplication.shared.recordPermission == .denied {
            Link(
              "Open microphone settings",
              destination: URL(string: UIApplication.openSettingsURLString)!)
          }
        }.frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, Theme.inset).padding(
          .top, 7
        ).padding(.bottom, 24)
      }
      VStack {
        if session.changedBrief {
          Text("This brief has been updated. Review the changes before starting.").font(.callout)
        }
        ActionButton(
          title: session.changedBrief
            ? "Use updated brief"
            : session.showingPreview
              ? "Preview call"
              : session.busy ? "Joining…" : step.canStart ? "Start conversation" : "Upcoming"
        ) {
          if session.changedBrief {
            session.acknowledge()
          } else if session.showingPreview {
            session.start(step, expectedVersion: OfflinePreview.versionId)
          } else if !acknowledged || AVAudioApplication.shared.recordPermission != .granted {
            permission = true
          } else {
            session.start(step)
          }
        }.disabled(session.busy || (!step.canStart && !session.changedBrief))
      }.padding(.horizontal, Theme.inset).padding(.bottom, 8)
    }.sheet(isPresented: $permission) {
      FittedSheet {
        VStack(alignment: .leading, spacing: 15) {
          HStack {
            Image(systemName: "mic.fill").font(.title).foregroundStyle(Theme.mint)
            Spacer()
            SheetClose { permission = false }
          }
          Text("Enable your microphone").font(.title.bold())
          Text(
            "Use your voice to speak with the simulated patient. Your conversation is transcribed for feedback. You can mute at any time."
          ).foregroundStyle(Theme.secondary)
          ActionButton(title: "Allow microphone") {
            acknowledged = true
            permission = false
            session.start(step)
          }
          Button("Not now") { permission = false }.frame(maxWidth: .infinity).frame(minHeight: 44)
        }.padding(Theme.inset)
      }
    }
  }
}
