import SwiftUI

private enum ReviewSheet: String, Identifiable {
  case rating, actions, timeline, transcript
  var id: String { rawValue }
}
struct CurrentReview {
  var attempt: Attempt?
  var review: Assessment?
  var transcript: Transcript?
  var passed: Bool?
  var pendingRecap: String?
  mutating func apply(_ detail: AttemptDetail, for attemptID: String) {
    let revision = detail.attempt.transcriptRevision
    if transcript?.revision != revision { transcript = nil }
    attempt = detail.attempt
    review = detail.review?.transcriptRevision == revision ? detail.review : nil
    passed = review == nil ? nil : detail.passed
    pendingRecap = detail.pendingRecap(for: attemptID)
  }
}
struct ReviewView: View {
  @EnvironmentObject var session: Session
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @Environment(\.scenePhase) private var phase
  @Environment(\.dynamicTypeSize) private var typeSize
  let encounter: Encounter
  @State private var current = CurrentReview()
  init(encounter: Encounter) {
    self.encounter = encounter
    if encounter.isPreview, let example = OfflinePreview.scenario(for: encounter.step) {
      let result = example.exampleReview(for: encounter)
      _current = State(initialValue: result)
    }
  }
  @State private var receivedTranscript = false
  private var visibleTurns: [SpokenTurn] {
    if let transcript {
      return transcript.turns.filter { !$0.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
    }
    return receivedTranscript ? [] : session.voice.provisionalTranscript(for: encounter.id)
  }
  private var isCurrentReview: Bool {
    if case .review(let active) = session.destination { return active.id == encounter.id }
    return false
  }
  private var attempt: Attempt? { current.attempt }
  private var review: Assessment? { current.review }
  private var transcript: Transcript? { current.transcript }
  @State private var sheet: ReviewSheet?
  @State private var transcriptEvidence: Evidence?
  @State private var selected: String?
  @State private var error = ""
  @State private var retrying = false
  private var preparing: Bool {
    !encounter.isPreview && review == nil
      && attempt?.reviewStatus != "unavailable" && attempt?.reviewStatus != "failed"
  }
  private var moments: [Moment] { review?.moments.sorted { $0.atMs < $1.atMs } ?? [] }
  private var focused: Moment? {
    let saved = review.flatMap { session.lastMoment(encounter, revision: $0.transcriptRevision) }
    return moments.first { $0.id == (selected ?? saved) } ?? moments.first
  }
  private func select(_ moment: Moment) {
    selected = moment.id
    if let review {
      session.selectMoment(moment.id, in: encounter, revision: review.transcriptRevision)
    }
  }
  private func refresh() async throws {
    let api = session.api
    let detail = try await api.fetch("attempts/" + encounter.id, AttemptDetail.self)
    try Task.checkCancellation()
    let rev = detail.attempt.transcriptRevision
    guard detail.attempt.id == encounter.id, rev >= (attempt?.transcriptRevision ?? 0) else { return }
    if attempt?.transcriptRevision != rev {
      selected = nil
      transcriptEvidence = nil
    }
    let statusChanged = attempt?.transcriptStatus != detail.attempt.transcriptStatus
    current.apply(detail, for: encounter.id)
    if encounter.isReplay && detail.attempt.outcome == "ended_by_student" {
      session.recordReplay(encounter)
    }
    if transcript == nil || statusChanged || detail.attempt.transcriptStatus != "complete" {
      do {
        let result = try await api.fetch(
          "attempts/" + encounter.id + "/transcript?revision=" + String(rev), Transcript.self)
        try Task.checkCancellation()
        if result.revision == rev, attempt?.transcriptRevision == rev {
          receivedTranscript = true
          current.transcript = result
        }
      } catch {
        if (error as? ClientError)?.status == 409, attempt?.transcriptRevision == rev {
          current.review = nil
          current.passed = nil
          current.pendingRecap = nil
          selected = nil
        }
        throw error
      }
    }
    error = ""
  }
  private var patientName: String { attempt?.patientName ?? encounter.step.callName }

  private func durationText(_ ms: Int) -> String {
    let seconds = max(0, ms / 1000)
    return seconds >= 60 ? "\(seconds / 60) min \(seconds % 60) sec" : "\(seconds) sec"
  }

  var body: some View {
    VStack(spacing: 0) {
      ScrollView {
        VStack(alignment: .leading, spacing: 16) {
          VStack(alignment: .leading, spacing: 12) {
            Text(
              encounter.step.isExam
                ? "Exam summary" : encounter.isReplay ? "Replay summary" : "Call summary"
            ).font(.largeTitle.bold()).accessibilityAddTraits(.isHeader)
            HStack(spacing: 12) {
              Portrait(step: encounter.step, size: 50)
              VStack(alignment: .leading, spacing: 2) {
                Text(patientName).font(.headline)
                Text(
                  (attempt.map { durationText($0.durationMs) + " · " } ?? "") + encounter.heading
                    + (encounter.isPreview ? " · Example" : "")
                ).font(.subheadline).foregroundStyle(Theme.secondary)
              }
            }
          }
          Problem(text: error)
          Problem(text: session.notice)
          if attempt?.outcome == "interrupted" {
            Text("Call interrupted").foregroundStyle(Theme.muted)
          }
          if let moment = encounter.moment, encounter.isReplay {
            VStack(alignment: .leading, spacing: 6) {
              Text("Replayed moment · " + clockText(moment.atMs)).font(.caption.bold())
                .foregroundStyle(Theme.mint)
              Text(moment.title).font(.headline)
            }.panel()
          }
          if let review, !encounter.isPreview || review.rating != nil {
            Button {
              sheet = .rating
            } label: {
              ratingCard(review, disclosure: true)
            }.buttonStyle(.plain).padding(.top, 8)
            callDebrief(review)
          } else if !(encounter.isPreview && encounter.isReplay) {
            feedbackState
            if let pendingRecap = current.pendingRecap {
              recapContent(pendingRecap).frame(maxWidth: .infinity, alignment: .leading).panel()
            }
          }
          reviewItems
          if attempt?.transcriptStatus == "partial" {
            Text("Only part of this conversation was available.").font(.footnote).foregroundStyle(
              Theme.muted)
          }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, Theme.inset)
        .padding(.top, 6)
        .padding(.bottom, 12)
      }
      VStack(spacing: 8) {
        if encounter.isReplay, let original = session.originalEncounter(for: encounter), let moment = encounter.moment {
          ActionButton(title: "Retry this moment") {
            session.start(
              encounter.step, parent: original, moment: moment, revision: encounter.parentRevision, replayCue: encounter.replayCue)
          }.disabled(session.busy)
        } else if !preparing && (!encounter.step.isExam || current.passed == false || review?.rating == nil)
          && (!encounter.isPreview || session.showingPreview),
          let currentStep = session.course?.steps.first(where: {
            $0.id == encounter.step.id && $0.canStart
          })
        {
          ActionButton(title: encounter.step.isExam ? "Retry exam" : "Practice again") { session.brief(currentStep) }
        }
        ActionButton(title: backTitle, primary: false, action: goBack)
      }
      .padding(.horizontal, Theme.inset)
      .padding(.vertical, 8)
    }.animation(
      reduceMotion ? nil : .smooth(duration: 0.25), value: current.review?.transcriptRevision
    ).task(id: phase == .active && isCurrentReview) {
      guard phase == .active, isCurrentReview, !encounter.isPreview else { return }
      await pollVisible({ try await refresh() }, failed: { error = $0.localizedDescription })
    }
    .sheet(item: $sheet) { item in
      ScrollViewReader { scroll in reviewSheet(item, scroll: scroll) }
    }
  }
  private func reviewSheet(_ item: ReviewSheet, scroll: ScrollViewProxy) -> some View {
    FittedSheet {
      HStack(alignment: .center) {
        Text(
          item == .rating
            ? (encounter.step.isExam ? "Exam rating" : "Overall rating")
            : item == .actions
              ? "Expected actions" : item == .timeline ? "Call timeline" : "Full transcript"
        )
        .font(Theme.sheetTitle)
        Spacer()
        SheetClose { sheet = nil }
      }.padding(.horizontal, Theme.inset).padding(.top, 22).padding(.bottom, 10)
    } content: {
      VStack(alignment: .leading, spacing: item == .transcript ? 7 : 18) {
        sheetContent(item, scroll: scroll)
      }
      .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, Theme.inset)
      .padding(.bottom, 16)
    } footer: {
      if item == .timeline, let m = focused, let review,
        transcript?.turns.contains(where: { $0.id == m.excerpt.turnId }) == true
      {
        ActionButton(title: "Retry selected moment") {
          select(m)
          let boundary = m.turnIds.last
          let cue = transcript?.turns.prefix { $0.id != boundary }.last {
            $0.speaker == "patient" && $0.finality == "final" && $0.delivery == "played" && !$0.text.isEmpty
          }?.text
          sheet = nil
          session.start(encounter.step, parent: encounter, moment: m,
                        revision: review.transcriptRevision, replayCue: cue)
        }.disabled(session.busy).padding(.horizontal, Theme.inset).padding(.bottom, 10)
      }
    }
  }
  private var backTitle: String {
    encounter.isReplay ? "Back to original summary" : "Back to course"
  }
  private func goBack() {
    if encounter.isReplay { session.original(encounter) } else { session.learn() }
  }
  @ViewBuilder private var reviewItems: some View {
    let practice = !encounter.step.isExam && !encounter.isReplay
    let hasObjectives = practice && !(review?.objectives.isEmpty ?? true)
    let hasTimeline = practice && (hasObjectives || !moments.isEmpty)
    let groups = TranscriptGroup.make(from: transcript?.turns ?? visibleTurns)
    let count = groups.count
    if !encounter.isPreview, attempt?.phase == "ended", receivedTranscript, count > 0,
      groups.allSatisfy({ $0.first.speaker != "patient" }) {
      Text("No patient reply was transcribed for this call.")
        .font(.footnote).foregroundStyle(Theme.secondary)
    }
    if hasTimeline || count > 0 {
      VStack(alignment: .leading, spacing: 8) {
        if hasTimeline {
          Text("Review your call").font(.title2.bold()).accessibilityAddTraits(.isHeader)
        }
        VStack(spacing: 0) {
          if hasObjectives {
            reviewLink(
              "Expected actions", "See how you did against the objectives", "checklist", .actions,
              divider: true)
          }
          if hasTimeline {
            reviewLink(
              "Call timeline", "Review and retry key moments", "clock", .timeline,
              divider: count > 0)
          }
          if count > 0 {
            reviewLink(
              "Full transcript", count == 1 ? "1 turn" : "\(count) turns", "text.bubble",
              .transcript)
          }
        }.panel(inset: 0)
      }
    }
  }
  private var feedbackState: some View {
    let waitingForTranscript = attempt == nil || attempt?.phase != "ended" || attempt?.transcriptStatus == "pending"
    return VStack(alignment: .leading, spacing: 12) {
      HStack(spacing: 12) {
        if preparing {
          ProgressView().tint(Theme.mint).accessibilityHidden(true)
        } else {
          Image(systemName: "text.bubble").foregroundStyle(Theme.secondary)
        }
        Text(preparing ? (waitingForTranscript ? "Finishing your call" : "Preparing feedback") : statusTitle)
          .font(.headline)
      }
      if preparing {
        Text(waitingForTranscript
          ? "Saving the conversation. Your transcript will appear below as it arrives."
          : "Reviewing your conversation against the case objectives. You can return to the course while you wait.")
          .font(.subheadline).foregroundStyle(Theme.secondary)
      } else if attempt?.reviewStatus == "failed" {
        ActionButton(title: retrying ? "Retrying…" : "Retry feedback", primary: false) {
          retrying = true
          Task {
            defer { retrying = false }
            do {
              try await session.api.data("attempts/" + encounter.id + "/review/retry", method: "POST", body: [:])
              try await refresh()
            } catch { self.error = error.localizedDescription }
          }
        }.disabled(retrying)
      }
    }.panel()
  }

  private func callDebrief(_ result: Assessment) -> some View {
    let gap = result.objectives.first { ["partly_demonstrated", "not_observed"].contains($0.status) }
    let advice: String
    if let next = result.nextStep, !next.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
      advice = next
    } else if let gap {
      advice = gap.label
    } else if result.objectives.contains(where: { $0.status == "cannot_assess" }) || result.objectives.isEmpty {
      advice = "The available evidence doesn’t point to a specific change yet."
    } else {
      advice = "You demonstrated every assessed skill in this call."
    }
    let turns = transcript?.revision == result.transcriptRevision ? visibleTurns : []
    let source = gap?.evidence.last(where: { evidence in
      turns.contains { $0.id == evidence.turnId && $0.text.contains(evidence.quote) }
    })
    return VStack(alignment: .leading, spacing: 14) {
      recapContent(recapText(for: result, turns: turns))
      Divider()
      Text("What to improve").font(.headline).accessibilityAddTraits(.isHeader)
      Text(advice).fixedSize(horizontal: false, vertical: true)
      if let source {
        Button {
          transcriptEvidence = source
          sheet = .transcript
        } label: {
          Label("View that exchange", systemImage: "text.bubble")
            .font(.subheadline.weight(.semibold))
        }
        .tint(Theme.mint)
      }
    }.frame(maxWidth: .infinity, alignment: .leading).panel()
  }

  private func recapContent(_ summary: String) -> some View {
    VStack(alignment: .leading, spacing: 14) {
      Text("Call recap").font(.headline).accessibilityAddTraits(.isHeader)
      Text(summary).fixedSize(horizontal: false, vertical: true)
    }
  }

  private func recapText(for result: Assessment, turns: [SpokenTurn]) -> String {
    // Earlier reviews contain a score count. Show the saved exchange behind it.
    guard result.summary.hasSuffix(" assessable objectives fully demonstrated.") else { return result.summary }
    let verified = turns.filter { $0.finality == "final" && ["captured", "played"].contains($0.delivery) }
    let evidenceIDs = Set(result.objectives.flatMap(\.evidence).map(\.turnId))
    let pairs = zip(verified, verified.dropFirst()).filter { $0.0.speaker == "student" && $0.1.speaker == "patient" }
    let example = pairs.first { evidenceIDs.contains($0.0.id) || evidenceIDs.contains($0.1.id) } ?? pairs.first
    if let (learner, patient) = example {
      func quote(_ text: String) -> String {
        if text.count <= 180 { return text }
        let prefix = text.prefix(180)
        return (prefix.lastIndex(of: " ").map { String(prefix[..<$0]) } ?? String(prefix)) + "…"
      }
      return "You said “" + quote(learner.text) + "” The patient said “" + quote(patient.text) + "”"
    }
    if let line = verified.first, verified.allSatisfy({ $0.speaker == line.speaker }) {
      return line.speaker == "student" ? "Only your side of the call was available to review."
        : "Only the patient’s side of the call was available to review."
    }
    return result.summary
  }

  private var statusTitle: String {
    if encounter.isPreview, let scenario = OfflinePreview.scenario(for: encounter.step) {
      return "You reached " + String(visibleTurns.count) + " of " + String(scenario.callTurns(for: encounter).count)
        + " sample turns. Finish the conversation to see its example rating."
    }
    return switch attempt?.reviewStatus {
    case "failed": "Feedback could not be prepared."
    case "unavailable": "There is insufficient evidence for feedback."
    default: "Preparing your feedback…"
    }
  }
  private func ratingCard(_ result: Assessment, disclosure: Bool = false) -> some View {
    VStack(alignment: .leading, spacing: 8) {
      if disclosure {
        HStack {
          Text("Overall rating").font(.subheadline)
          Spacer()
          Image(systemName: "chevron.right")
        }.foregroundStyle(Theme.secondary)
      } else if !encounter.step.isExam {
        Text(patientName + " · " + encounter.heading).font(
          .subheadline.weight(.semibold)
        ).foregroundStyle(Theme.secondary)
      }
      ratingScores(result)
      if let passed = current.passed {
        Label(passed ? "Passed" : "Not passed",
              systemImage: passed ? "checkmark.circle.fill" : "flag")
          .font(.subheadline.weight(.semibold)).foregroundStyle(Theme.secondary)
      }
      if result.rating != nil {
        let count = result.objectives.filter { $0.status == "demonstrated" }.count
        let total = result.objectives.count
        let unit = encounter.step.isExam ? "criteria" : "objectives"
        Text("\(count) of \(total) \(unit) fully demonstrated").font(.subheadline).foregroundStyle(
          Theme.secondary)
      }
      if !result.objectives.isEmpty {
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
              Text(s.replacingOccurrences(of: "_", with: " ").capitalizedSentence)
              Spacer()
              Text(String(n))
            }.font(.caption)
          }
        }
      }
    }.panel()
  }
  private func ratingScores(_ result: Assessment) -> some View {
    let scores =
      typeSize.isAccessibilitySize
      ? AnyLayout(VStackLayout(alignment: .leading, spacing: 4))
      : AnyLayout(HStackLayout(alignment: .firstTextBaseline, spacing: 12))
    return scores {
      Text(result.rating?.label ?? "Not enough evidence to score").font(.title.bold())
        .frame(maxWidth: .infinity, alignment: .leading)
      if let rating = result.rating {
        VStack(alignment: typeSize.isAccessibilitySize ? .leading : .trailing, spacing: 1) {
          Text(String(rating.percent) + "%").font(.title.bold()).foregroundStyle(Theme.secondary)
          if !encounter.step.isExam {
            Text("Objective score").font(.caption).foregroundStyle(Theme.muted)
          }
        }
      }
    }
  }
  private func resultColor(_ s: String) -> Color {
    switch s {
    case "demonstrated": Theme.mint
    case "partly_demonstrated": Theme.color("assessmentBlue")
    case "not_observed": Theme.color("amber")
    case "cannot_assess": Theme.color("assessmentLavender")
    default: Theme.muted
    }
  }
  private func reviewLink(
    _ title: String, _ subtitle: String, _ symbol: String, _ target: ReviewSheet,
    divider: Bool = false
  ) -> some View {
    Button {
      if target == .transcript { transcriptEvidence = nil }
      sheet = target
    } label: {
      HStack(spacing: 12) {
        Image(systemName: symbol).frame(width: 36, height: 36)
          .background(Theme.surface, in: Circle()).accessibilityHidden(true)
        VStack(alignment: .leading, spacing: 2) {
          Text(title).font(.headline)
          Text(subtitle).font(.caption).foregroundStyle(Theme.secondary)
        }
        .fixedSize(horizontal: false, vertical: true)
        .frame(maxWidth: .infinity, alignment: .leading)
        Image(systemName: "chevron.right").font(.subheadline.weight(.semibold))
          .foregroundStyle(Theme.secondary).accessibilityHidden(true)
      }
      .padding(.vertical, 8)
      .frame(minHeight: 58)
      .padding(.horizontal, 18)
      .contentShape(Rectangle())
    }
    .buttonStyle(.plain)
    .overlay(alignment: .bottom) {
      if divider { Divider().padding(.leading, 18 + 36 + 12).padding(.trailing, 18) }
    }
  }
  @ViewBuilder private func sheetContent(_ item: ReviewSheet, scroll: ScrollViewProxy) -> some View {
    if item == .transcript {
      let groups = TranscriptGroup.make(
        from: transcript?.turns ?? visibleTurns, retaining: transcriptEvidence?.turnId)
      let anchor = transcriptEvidence.flatMap { evidence in
        groups.first(where: { $0.contains(evidence.turnId) })?.id
      }
      VStack(alignment: .leading, spacing: 7) {
        if !encounter.isPreview && !receivedTranscript && !groups.isEmpty {
          Text("Live captions · awaiting transcript").font(.footnote).foregroundStyle(
            Theme.muted)
        }
        ForEach(groups) { group in turnView(group).id(group.id) }
        if groups.isEmpty {
          Text("No spoken words are available.").foregroundStyle(Theme.secondary)
        }
      }
      .onChange(of: anchor, initial: true) { _, target in
        if let target { scroll.scrollTo(target, anchor: .center) }
      }
    } else if let review {
      switch item {
      case .rating:
        ratingCard(review)
        if encounter.step.isExam {
          objectiveRows(review, showEvidence: false)
        }
        VStack(alignment: .leading, spacing: 12) {
          Text("How the score is calculated").font(.headline)
          Text(
            "Each demonstrated objective earns 1 point, partly demonstrated earns ½, and not observed earns 0. Unassessable objectives are excluded from the score."
          )
          .foregroundStyle(Theme.secondary)
          let assessable = review.objectives.filter { $0.status != "cannot_assess" }
          if !assessable.isEmpty {
            let points = assessable.reduce(0.0) {
              $0 + ($1.status == "demonstrated" ? 1 : $1.status == "partly_demonstrated" ? 0.5 : 0)
            }
            Text(String(format: "This call earned %g out of %d points.", points, assessable.count))
              .font(.subheadline.weight(.semibold))
          }
        }.panel()
      case .actions:
        Text("How your call matched the practice objectives.").font(.subheadline).foregroundStyle(
          Theme.secondary)
        objectiveRows(review, showEvidence: true)
      case .timeline:
        Text("Choose a moment to review or retry.").font(.subheadline).foregroundStyle(
          Theme.secondary)
        if moments.isEmpty {
          Text("No assessable moments in this call.")
        } else {
          VStack(spacing: 0) {
            ForEach(moments) { m in
              let active = focused?.id == m.id
              Button {
                withAnimation(reduceMotion ? nil : .smooth(duration: 0.24)) { select(m) }
              } label: {
                HStack(spacing: 12) {
                  GeometryReader { g in
                    let mid = g.size.height / 2
                    Path { p in
                      p.move(to: CGPoint(x: 5, y: m.id == moments.first?.id ? mid : 0))
                      p.addLine(
                        to: CGPoint(x: 5, y: m.id == moments.last?.id ? mid : g.size.height))
                    }.stroke(Theme.border, lineWidth: 2)
                    Circle().fill(active ? Theme.mint : Theme.muted).frame(width: 10, height: 10)
                      .position(x: 5, y: mid)
                  }.frame(width: 10)
                  Text(clockText(m.atMs)).font(.caption.monospacedDigit().weight(.semibold))
                    .foregroundStyle(active ? Theme.mint : Theme.secondary)
                  VStack(alignment: .leading, spacing: 3) {
                    Text(m.title).font(.subheadline.weight(active ? .semibold : .regular))
                    let count = session.replayCount(
                      m, in: encounter, revision: review.transcriptRevision)
                    if count > 0 {
                      Text(count == 1 ? "Replayed once" : "Replayed " + String(count) + " times")
                        .font(.caption).foregroundStyle(Theme.mint)
                    }
                  }.frame(maxWidth: .infinity, alignment: .leading).padding(.vertical, 12)
                }.padding(.horizontal, 12).frame(minHeight: 52)
                  .background(
                    active ? Theme.surface : .clear, in: RoundedRectangle(cornerRadius: 12)
                  )
                  .contentShape(Rectangle())
              }.buttonStyle(.plain).accessibilityAddTraits(active ? .isSelected : [])
            }
          }.panel()
        }
        if let m = focused {
          VStack(alignment: .leading, spacing: 12) {
            HStack {
              Text("Selected exchange")
              Spacer()
              Text(clockText(m.atMs)).monospacedDigit()
            }
            .font(.caption.weight(.semibold)).foregroundStyle(Theme.secondary)
            Text(m.title).font(.title3.bold())
            if let turn = transcript?.turns.first(where: { $0.id == m.excerpt.turnId }) {
              Text(
                turn.speaker == "patient"
                  ? patientName : encounter.isPreview ? "Sample learner" : "You"
              ).font(
                .caption.bold()
              ).foregroundStyle(Theme.mint)
              Text(m.excerpt.quote)
              Divider()
              Text(m.explanation).font(.callout).foregroundStyle(Theme.secondary)
            } else {
              Text("Updating transcript…")
            }
          }.panel()
        }
      case .transcript: EmptyView()
      }
    } else {
      Text(statusTitle)
    }
  }
  private func objectiveRows(_ review: Assessment, showEvidence: Bool) -> some View {
    VStack(alignment: .leading, spacing: 12) {
      ForEach(review.objectives) { row in
        if row.id != review.objectives.first?.id { Divider() }
        HStack(alignment: .top, spacing: 12) {
          Image(
            systemName: row.status == "demonstrated"
              ? "checkmark.circle.fill"
              : row.status == "partly_demonstrated" ? "circle.lefthalf.filled" : "minus.circle"
          )
          .foregroundStyle(resultColor(row.status)).accessibilityHidden(true)
          VStack(alignment: .leading, spacing: 4) {
            Text(row.label).font(.headline)
            Text(row.statusLabel).font(.caption.weight(.semibold)).foregroundStyle(
              resultColor(row.status))
            if showEvidence {
              Text(row.explanation).font(.subheadline).foregroundStyle(Theme.secondary)
              ForEach(Array(row.evidence.enumerated()), id: \.offset) { _, evidence in
                Button("“" + evidence.quote + "”") {
                  if let moment = moments.first(where: { $0.excerpt.turnId == evidence.turnId })
                    ?? moments.first(where: { $0.turnIds.contains(evidence.turnId) })
                  {
                    select(moment)
                    sheet = .timeline
                  } else {
                    transcriptEvidence = evidence
                    sheet = .transcript
                  }
                }.font(.footnote).foregroundStyle(Theme.mint).multilineTextAlignment(.leading)
              }
            }
          }
        }
      }
    }.panel()
  }
  private func turnView(_ group: TranscriptGroup) -> some View {
    let turn = group.first
    let patient = turn.speaker == "patient"
    return VStack(alignment: .leading, spacing: 5) {
      HStack(alignment: .firstTextBaseline, spacing: 6) {
        Text(patient ? patientName : encounter.isPreview ? "Sample learner" : "You")
          .font(.caption.weight(.semibold))
          .foregroundStyle(patient ? Theme.mint : Theme.secondary)
        Spacer()
        Text(clockText(turn.startMs)).monospacedDigit().font(.caption2).foregroundStyle(Theme.muted)
      }
      Text(transcriptLine(group)).font(.callout).fixedSize(horizontal: false, vertical: true)
      if turn.interrupted || turn.finality != "final" {
        Text(turn.interrupted ? "Interrupted" : "Provisional").font(.caption).foregroundStyle(
          Theme.muted)
      }
    }.padding(.horizontal, 12).padding(.vertical, 9).frame(maxWidth: .infinity, alignment: .leading)
      .background(patient ? Theme.surface : Theme.bg, in: RoundedRectangle(cornerRadius: 13))
      .accessibilityElement(children: .combine)
  }

  private func transcriptLine(_ group: TranscriptGroup) -> AttributedString {
    var line = AttributedString()
    for fragment in group.fragments where !fragment.text.isEmpty {
      if !line.characters.isEmpty { line += AttributedString(" ") }
      let text = fragment.text
      if let range = fragment.emphasis(for: transcriptEvidence) {
        line += AttributedString(String(text[..<range.lowerBound]))
        var highlighted = AttributedString(String(text[range]))
        highlighted.backgroundColor = Theme.mint.opacity(0.25)
        line += highlighted
        line += AttributedString(String(text[range.upperBound...]))
      } else {
        line += AttributedString(text)
      }
    }
    return line.characters.isEmpty ? AttributedString("No spoken words in this excerpt.") : line
  }
}
