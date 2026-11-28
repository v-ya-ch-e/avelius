import AVFAudio
import SwiftUI

struct LearnView: View {
  @EnvironmentObject var session: Session
  @ScaledMetric(relativeTo: .body) private var rowHeight: CGFloat = 149
  @State private var accessMenu = false
  @State private var selectedBrief: LearningStep?
  @State private var previewVersion = ""
  var body: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 0) {
        HStack {
          Artwork(name: "wordmark").frame(width: 120, height: 24)
          Spacer()
          Button {
            accessMenu = true
          } label: {
            Image(systemName: "person.fill").frame(width: 44, height: 44).background(
              Theme.border, in: Circle())
          }.buttonStyle(.plain).accessibilityLabel("Learner account")
        }.padding(.bottom, 14)
        if session.showingPreview {
          Label("Sample path · updates when published", systemImage: "eye")
            .font(.subheadline).foregroundStyle(Theme.mint).padding(.bottom, 8)
        }
        Problem(text: session.pathError)
        Problem(text: session.notice)
        if let path = session.path, !path.steps.isEmpty {
          ForEach(Array(path.steps.enumerated()), id: \.element.id) { index, step in
            PathRow(
              step: step, left: index.isMultiple(of: 2), last: index == path.steps.count - 1,
              height: rowHeight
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
          }
        } else if session.loaded {
          Text("Your practice will appear here when it is ready.").padding(.vertical, 50)
            .foregroundStyle(Theme.secondary)
        } else if session.notice.isEmpty {
          ProgressView("Loading learning path").padding(.vertical, 50)
        }
      }.padding(.horizontal, Theme.inset).padding(.top, 8)
    }
    .onChange(of: session.showingPreview) { wasPreview, nowPreview in
      if wasPreview, !nowPreview, let selectedBrief {
        self.selectedBrief = session.publishedMatch(for: selectedBrief)
      }
    }
    .sheet(item: $selectedBrief) { initial in
      if let step = session.path?.steps.first(where: { $0.id == initial.id }) {
        VStack(alignment: .leading, spacing: 16) {
          HStack {
            Text("Case brief").font(.title.bold())
            Spacer()
            Button("Done") { selectedBrief = nil }
          }
          if session.showingPreview {
            Text("Sample brief").font(.subheadline).foregroundStyle(Theme.mint)
          }
          HStack {
            Portrait(step: step, size: 60)
            VStack(alignment: .leading) {
              Text(step.patientName).font(.headline)
              Text(step.patientSubtitle).font(.caption)
            }
          }
          Text(step.title).font(.title2.bold())
          Text(step.brief)
          Label(String(step.estimatedMinutes) + " min", systemImage: "clock")
          if !step.isExam {
            Text("Practice goals").font(.headline)
            ForEach(Array(step.objectives.enumerated()), id: \.offset) { _, o in
              Label(o, systemImage: "checkmark.circle")
            }
          }
          if previewVersion != session.path?.versionId {
            Text("This brief has been updated. Review the changes before starting.")
          }
          if let id = step.latestAttemptId {
            Button("View last attempt") {
              selectedBrief = nil
              session.destination = .review(
                Encounter(id: id, version: session.path?.versionId ?? "", step: step))
            }
          }
          ActionButton(
            title: previewVersion != session.path?.versionId
              ? "Use updated brief" : session.showingPreview ? "Preview call" : "Start case"
          ) {
            if previewVersion != session.path?.versionId {
              previewVersion = session.path?.versionId ?? ""
              return
            }
            selectedBrief = nil
            if session.showingPreview {
              session.start(step, expectedVersion: previewVersion)
            } else if UserDefaults.standard.bool(forKey: "transcriptionAcknowledged")
              && AVAudioApplication.shared.recordPermission == .granted
            {
              session.start(step, expectedVersion: previewVersion)
            } else {
              session.brief(step)
            }
          }.disabled(!step.canStart && previewVersion == session.path?.versionId)
        }.padding(Theme.inset).presentationDetents([.large]).presentationDragIndicator(.visible)
          .presentationBackground(Theme.panel)
      } else {
        Text("This step changed.").onAppear { selectedBrief = nil }
      }
    }
    .alert("Learner workspace", isPresented: $accessMenu) {
      Button("Done", role: .cancel) {}
    } message: {
      Text("Single-user demo on doubleu.team")
    }
  }
}
private struct PathRow: View {
  let step: LearningStep, left: Bool, last: Bool, height: CGFloat, open: () -> Void
  var completed: Bool { step.status == "completed" }
  var highlighted: Bool { step.status == "current" || completed || step.isExam }
  var body: some View {
    Button(action: open) {
      HStack(spacing: 15) {
        if left { avatar }
        VStack(alignment: .leading, spacing: 5) {
          Text(
            step.isExam
              ? "Exam" : completed ? "Completed" : step.status == "current" ? "Up next" : "Upcoming"
          ).font(.subheadline.weight(.semibold)).foregroundStyle(
            highlighted ? Theme.mint : Theme.muted)
          Text(step.title).font(.title3.weight(.semibold)).fixedSize(
            horizontal: false, vertical: true)
          Text(step.patientName + " · " + String(step.estimatedMinutes) + " min").font(.subheadline)
            .foregroundStyle(Theme.secondary)
        }.frame(maxWidth: .infinity, alignment: .leading)
        if !left { avatar }
      }.padding(.horizontal, 6).frame(minHeight: height).contentShape(Rectangle())
    }.buttonStyle(.plain).background {
      if !last {
        GeometryReader { g in
          let width = g.size.width
          let h = g.size.height
          let from = left ? CGFloat(51) : width - 57
          let to = left ? width - 57 : CGFloat(51)
          Path { p in
            p.move(to: CGPoint(x: from, y: h / 2))
            p.addCurve(
              to: CGPoint(x: to, y: h * 1.5), control1: CGPoint(x: from, y: h),
              control2: CGPoint(x: to, y: h))
          }.stroke(completed ? Theme.mint.opacity(0.5) : Theme.border, lineWidth: 4)
        }.allowsHitTesting(false)
      }
    }.accessibilityElement(children: .combine)
  }
  var avatar: some View {
    Portrait(step: step, size: 80).padding(3).background(Theme.bg, in: Circle()).overlay(
      Circle().stroke(
        highlighted ? Theme.mint : Theme.border, lineWidth: step.status == "current" ? 3 : 1.5)
    ).overlay(alignment: .bottomTrailing) {
      if completed {
        Image(systemName: "checkmark").font(.caption.bold()).frame(width: 24, height: 24)
          .background(Theme.mint, in: Circle()).foregroundStyle(Theme.bg)
      }
    }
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
          if session.showingPreview {
            Text("Sample brief").font(.subheadline).foregroundStyle(Theme.mint)
          }
          VStack(alignment: .leading, spacing: 16) {
            Label("Patient conversations", systemImage: "graduationcap").font(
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
          }.padding(22).frame(maxWidth: .infinity, alignment: .leading).background(
            Theme.panel, in: RoundedRectangle(cornerRadius: 34)
          ).overlay(RoundedRectangle(cornerRadius: 34).stroke(Theme.border))
          if !step.isExam && !step.objectives.isEmpty {
            Text("Your objectives").font(.title2.bold())
            ForEach(Array(step.objectives.enumerated()), id: \.offset) { _, label in
              Label(label, systemImage: "checkmark.circle").font(.body)
            }
          }
          if let id = step.latestAttemptId {
            Button("View last attempt") {
              session.destination = .review(
                Encounter(id: id, version: session.path?.versionId ?? "", step: step))
            }
          }
          Problem(text: session.notice)
          Problem(text: session.pathError)
          if !session.showingPreview && AVAudioApplication.shared.recordPermission == .denied {
            Link(
              "Open microphone settings",
              destination: URL(string: UIApplication.openSettingsURLString)!)
          }
        }.frame(maxWidth: .infinity, alignment: .leading).padding(Theme.inset)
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
            session.start(step, expectedVersion: OfflinePreview.path.versionId)
          } else if !acknowledged || AVAudioApplication.shared.recordPermission != .granted {
            permission = true
          } else {
            session.start(step)
          }
        }.disabled(session.busy || (!step.canStart && !session.changedBrief))
      }.padding(.horizontal, Theme.inset).padding(.bottom, 8)
    }.sheet(isPresented: $permission) {
      VStack(alignment: .leading, spacing: 15) {
        Image(systemName: "mic.fill").font(.title).foregroundStyle(Theme.mint)
        Text("Enable your microphone").font(.title.bold())
        Text(
          "Use your voice to speak with the simulated patient. Your conversation is transcribed for feedback. You can mute at any time."
        ).foregroundStyle(Theme.secondary)
        ActionButton(title: "Allow microphone") {
          acknowledged = true
          permission = false
          session.start(step)
        }
        ActionButton(title: "Not now", primary: false) { permission = false }
      }.padding(Theme.inset).presentationDragIndicator(.visible).presentationDetents([
        .medium, .large,
      ]).presentationBackground(Theme.panel)
    }
  }
}
