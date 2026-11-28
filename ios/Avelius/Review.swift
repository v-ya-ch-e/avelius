import SwiftUI

private enum ReviewSheet: String, Identifiable {
  case rating, actions, timeline, transcript
  var id: String { rawValue }
}
struct CurrentReview {
  var attempt: Attempt?
  var review: Assessment?
  var transcript: Transcript?
  mutating func apply(_ detail: AttemptDetail) {
    let revision = detail.attempt.transcriptRevision
    if transcript?.revision != revision { transcript = nil }
    attempt = detail.attempt
    review = detail.review?.transcriptRevision == revision ? detail.review : nil
  }
}
struct ReviewView: View {
  @EnvironmentObject var session: Session
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @Environment(\.scenePhase) private var phase
  let encounter: Encounter
  @State private var current = CurrentReview()
  init(encounter: Encounter) {
    self.encounter = encounter
    if encounter.isPreview, let example = OfflinePreview.scenario(for: encounter.step) {
      _current = State(initialValue: example.exampleReview(for: encounter))
    }
  }
  @State private var receivedTranscript = false
  private var visibleTurns: [SpokenTurn] {
    if let transcript { return transcript.turns }
    return receivedTranscript ? [] : session.voice.provisionalTranscript(for: encounter.id)
  }
  private var attempt: Attempt? { current.attempt }
  private var review: Assessment? { current.review }
  private var transcript: Transcript? { current.transcript }
  @State private var sheet: ReviewSheet?
  @State private var evidenceTurn: String?
  @State private var selected: String?
  @State private var error = ""
  private var moments: [Moment] { review?.moments.sorted { $0.atMs < $1.atMs } ?? [] }
  private var focused: Moment? { moments.first { $0.id == selected } ?? moments.first }
  private func refresh() async throws {
    let api = session.api
    let detail = try await api.fetch("attempts/" + encounter.id, AttemptDetail.self)
    try Task.checkCancellation()
    let rev = detail.attempt.transcriptRevision
    if attempt?.transcriptRevision != rev {
      selected = nil
      evidenceTurn = nil
    }
    current.apply(detail)
    if transcript == nil {
      do {
        let result = try await api.fetch(
          "attempts/" + encounter.id + "/transcript?revision=" + String(rev), Transcript.self)
        try Task.checkCancellation()
        if result.revision == rev {
          receivedTranscript = true
          current.transcript = result
        }
      } catch {
        if (error as? ClientError)?.status == 409 {
          current.review = nil
          selected = nil
        }
        throw error
      }
    }
    error = ""
  }
  var body: some View {
    VStack(spacing: 0) {
      ScrollView {
        VStack(alignment: .leading, spacing: 20) {
          BackControl { session.learn() }
          Text(encounter.isPreview ? "Sample call summary" : "Call summary").font(
            .largeTitle.bold())
          if encounter.isPreview {
            Text("Example feedback from a scripted exchange.").font(.subheadline).foregroundStyle(
              Theme.mint)
          }
          HStack {
            Portrait(step: encounter.step, size: 50)
            VStack(alignment: .leading) {
              Text(attempt?.patientName ?? encounter.step.patientName).font(.headline)
              Text((attempt.map { clockText($0.durationMs) + " · " } ?? "") + encounter.heading)
                .font(.subheadline).foregroundStyle(Theme.secondary)
            }
          }
          Problem(text: error)
          Problem(text: session.notice)
          if attempt?.outcome == "interrupted" {
            Text("Call interrupted").foregroundStyle(Theme.muted)
          }
          if let review {
            Button {
              sheet = .rating
            } label: {
              ratingCard(review)
            }.buttonStyle(.plain)
            if encounter.step.isExam {
              Text("Exam feedback").font(.title2.bold())
              Text(review.summary).panel()
            } else {
              Text("Review your call").font(.title2.bold())
              VStack(spacing: 0) {
                reviewLink(
                  "Expected actions", "See how you did against the objectives", "checklist",
                  .actions)
                Divider()
                reviewLink("Call timeline", "Review and retry key moments", "clock", .timeline)
              }.panel()
            }
          } else {
            VStack(alignment: .leading, spacing: 12) {
              Text(statusTitle).font(.headline)
              if attempt?.reviewStatus == "failed" {
                Button("Retry feedback") {
                  Task {
                    do {
                      try await session.api.data(
                        "attempts/" + encounter.id + "/review/retry", method: "POST", body: [:])
                      try await refresh()
                    } catch { self.error = error.localizedDescription }
                  }
                }
              }
            }.panel()
          }
          if !visibleTurns.isEmpty {
            Button("Full transcript") {
              evidenceTurn = nil
              sheet = .transcript
            }.buttonStyle(CompactGlassButton())
          }
          if attempt?.transcriptStatus == "partial" {
            Text("Only part of this conversation was available.").font(.footnote).foregroundStyle(
              Theme.muted)
          }
        }.padding(Theme.inset).frame(maxWidth: .infinity, alignment: .leading)
      }
      ActionButton(title: "Back to learning path", primary: false) { session.learn() }.padding(
        .horizontal, Theme.inset
      ).padding(.bottom, 8)
    }.animation(
      reduceMotion ? nil : .smooth(duration: 0.25), value: current.review?.transcriptRevision
    ).task(id: phase) {
      guard phase == .active, !encounter.isPreview else { return }
      await pollVisible({ try await refresh() }, failed: { error = $0.localizedDescription })
    }
    .sheet(item: $sheet) { item in
      NavigationStack {
        ScrollView {
          VStack(alignment: .leading, spacing: 16) { sheetContent(item) }.padding(Theme.inset)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .navigationTitle(
          item == .rating
            ? encounter.step.isExam ? "Exam rating" : "Overall rating"
            : item == .actions
              ? "Expected actions" : item == .timeline ? "Call timeline" : "Full transcript"
        ).navigationBarTitleDisplayMode(.inline)
        .toolbar {
          ToolbarItem(placement: .topBarTrailing) {
            Button {
              sheet = nil
            } label: {
              Image(systemName: "xmark")
            }.accessibilityLabel("Close")
          }
        }
      }.learnerSheet().presentationDetents(
        [.medium, .large])
    }
  }
  private var statusTitle: String {
    switch attempt?.reviewStatus {
    case "failed": "Feedback could not be prepared."
    case "unavailable": "There is insufficient evidence for feedback."
    default: "Preparing your feedback…"
    }
  }
  private func ratingCard(_ result: Assessment) -> some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack {
        Text("Overall rating").font(.subheadline)
        Spacer()
        Image(systemName: "chevron.right")
      }.foregroundStyle(Theme.secondary)
      HStack {
        Text(result.rating?.label ?? "Objective evidence").font(.title.bold())
        Spacer()
        if let rating = result.rating {
          Text(String(rating.percent) + "%").font(.title.bold()).foregroundStyle(Theme.secondary)
        }
      }
      let count = result.objectives.filter { $0.status == "demonstrated" }.count
      Text(
        String(count) + " of "
          + String(result.objectives.filter { $0.status != "cannot_assess" }.count)
          + (encounter.step.isExam ? " criteria" : " objectives") + " fully demonstrated"
      ).foregroundStyle(Theme.secondary)
      if !encounter.step.isExam && !result.objectives.isEmpty {
        HStack(spacing: 3) {
          ForEach(result.objectives) { o in Capsule().fill(resultColor(o.status)).frame(height: 9) }
        }
        ForEach(
          ["demonstrated", "partly_demonstrated", "not_observed", "cannot_assess"], id: \.self
        ) { s in
          let n = result.objectives.filter { $0.status == s }.count
          if n > 0 {
            HStack {
              Circle().fill(resultColor(s)).frame(width: 8, height: 8)
              Text(s.replacingOccurrences(of: "_", with: " ").capitalized)
              Spacer()
              Text(String(n))
            }.font(.caption)
          }
        }
      }
    }.panel()
  }
  private func resultColor(_ s: String) -> Color {
    switch s {
    case "demonstrated": Theme.mint
    case "partly_demonstrated": Theme.secondary
    case "not_observed": Theme.color("amber")
    default: Theme.muted
    }
  }
  private func reviewLink(
    _ title: String, _ subtitle: String, _ symbol: String, _ target: ReviewSheet
  ) -> some View {
    Button {
      sheet = target
    } label: {
      HStack {
        Image(systemName: symbol).frame(width: 34, height: 34).background(
          Theme.surface, in: Circle())
        VStack(alignment: .leading) {
          Text(title).font(.headline)
          Text(subtitle).font(.caption).foregroundStyle(Theme.secondary)
        }
        Spacer()
        Image(systemName: "chevron.right")
      }.padding(.vertical, 8)
    }.buttonStyle(.plain)
  }
  @ViewBuilder private func sheetContent(_ item: ReviewSheet) -> some View {
    if item == .transcript {
      if let id = evidenceTurn, let turns = transcript?.turns,
        let i = turns.firstIndex(where: { $0.id == id })
      {
        ForEach(Array(turns[max(0, i - 1)...min(turns.count - 1, i + 1)])) { turn in turnView(turn)
        }
        Button("Show full transcript") { evidenceTurn = nil }
      } else {
        if !encounter.isPreview && !receivedTranscript && !visibleTurns.isEmpty {
          Text("On-device captions · awaiting transcript").font(.footnote).foregroundStyle(
            Theme.muted)
        }
        ForEach(visibleTurns) { turn in turnView(turn) }
      }
    } else if let review {
      switch item {
      case .rating:
        if let rating = review.rating {
          Text(rating.label + " · " + String(rating.percent) + "%").font(.title.bold())
        }
        Text(review.summary)
        let assessable = review.objectives.filter { $0.status != "cannot_assess" }
        if !assessable.isEmpty {
          let halfPoints = assessable.reduce(0) {
            $0 + ($1.status == "demonstrated" ? 2 : $1.status == "partly_demonstrated" ? 1 : 0)
          }
          Text(
            String(format: "%g of %d assessable points", Double(halfPoints) / 2, assessable.count)
          ).font(.subheadline.bold())
        }
        ForEach(review.objectives) { row in
          HStack {
            Text(row.label)
            Spacer()
            Text(row.statusLabel).foregroundStyle(resultColor(row.status))
          }
        }
        Text(
          "Each demonstrated objective earns 1 point. Partly demonstrated earns ½. Unassessable objectives are excluded."
        ).font(.footnote).foregroundStyle(Theme.secondary)
      case .actions:
        ForEach(review.objectives) { row in
          VStack(alignment: .leading, spacing: 6) {
            Text(row.label).font(.headline)
            Text(row.statusLabel).foregroundStyle(resultColor(row.status))
            Text(row.explanation)
            ForEach(Array(row.evidence.enumerated()), id: \.offset) { _, e in
              Button("“" + e.quote + "”") {
                if let moment = moments.first(where: { $0.turnIds.contains(e.turnId) }) {
                  selected = moment.id
                  sheet = .timeline
                } else {
                  evidenceTurn = e.turnId
                  sheet = .transcript
                }
              }.foregroundStyle(Theme.secondary)
            }
          }.panel()
        }
      case .timeline:
        if moments.isEmpty { Text("No assessable moments in this call.") }
        ForEach(moments) { m in
          Button {
            withAnimation(reduceMotion ? nil : .smooth(duration: 0.24)) { selected = m.id }
          } label: {
            HStack {
              Text(clockText(m.atMs)).monospacedDigit()
              Text(m.title)
              Spacer()
              Image(systemName: focused?.id == m.id ? "checkmark.circle.fill" : "circle")
                .contentTransition(.symbolEffect(.replace))
            }
          }
        }
        if let m = focused {
          Divider()
          Text("Selected exchange").font(.headline)
          if let turns = transcript?.turns,
            let idx = turns.firstIndex(where: { $0.id == m.excerpt.turnId })
          {
            ForEach(Array(turns[max(0, idx - 1)...min(turns.count - 1, idx + 1)])) { t in
              turnView(t)
            }
            Text(m.explanation).font(.callout).foregroundStyle(Theme.secondary)
            ActionButton(title: "Retry selected moment") {
              sheet = nil
              session.start(
                encounter.step, parent: encounter, moment: m, revision: review.transcriptRevision)
            }.disabled(session.busy)
          } else {
            Text("Updating transcript…")
          }
        }
      case .transcript: EmptyView()
      }
    } else {
      Text(statusTitle)
    }
  }
  private func turnView(_ turn: SpokenTurn) -> some View {
    VStack(alignment: .leading, spacing: 4) {
      Text(
        (turn.speaker == "patient" ? encounter.step.patientName : "You") + " · "
          + clockText(turn.startMs)
      ).font(.caption.bold()).foregroundStyle(Theme.muted)
      Text(turn.text)
      if turn.interrupted || turn.finality != "final" {
        Text(turn.interrupted ? "Interrupted" : "Provisional").font(.caption).foregroundStyle(
          Theme.muted)
      }
    }
  }
}
