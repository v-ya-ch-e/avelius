import Foundation

struct PreviewRun: Codable {
  var started = Date()
  var offsets = [0]
  var durationMs: Int?
  var interrupted = false
  var learnerOpens: Bool?

  func elapsed() -> Int {
    max(offsets.last ?? 0, Int(Date().timeIntervalSince(started) * 1000))
  }
}

/// Fictional examples for exploring the learner screens before a path is published.
struct PreviewCase {
  let key, name, title, brief: String
  let topic, lessonTitle: String
  let age, minutes: Int
  let objectives: [String]
  let dialogue: [String]  // Alternating patient and learner lines.
  var isExam: Bool { key == "eva" }

  var step: LearningStep {
    LearningStep(
      id: "preview-" + key, kind: isExam ? "exam" : "practice",
      title: title, topic: topic, patientName: name, portraitKey: key,
      brief: brief, status: "upcoming", ageYears: age,
      estimatedMinutes: minutes, objectives: isExam ? [] : objectives, canStart: true,
      latestAttemptId: nil, briefPresentation: key == "mara" || isExam ? "page" : "sheet",
      lessonTitle: lessonTitle)
  }

  var turns: [SpokenTurn] {
    let offsets = key == "mara" ? [0, 31000, 74000, 82000, 106000, 209000, 217000] : []
    return dialogue.enumerated().map { i, line in
      SpokenTurn(
        id: key + "-line-" + String(i), speaker: i.isMultiple(of: 2) ? "patient" : "student",
        text: line, finality: "final", delivery: "sample",
        startMs: offsets.indices.contains(i) ? offsets[i] : i * 5000, interrupted: false)
    }
  }

  func callTurns(for encounter: Encounter) -> [SpokenTurn] {
    guard encounter.previewRun?.learnerOpens == true, !encounter.isReplay else { return turns }
    let greeting = SpokenTurn(id: key + "-introduction", speaker: "student",
      text: "Hello. What would you like to talk about today?", finality: "final", delivery: "sample",
      startMs: 0, interrupted: false)
    return [greeting] + turns
  }
  func firstLine(for encounter: Encounter) -> Int {
    encounter.moment.flatMap { moment in turns.firstIndex { $0.id == moment.excerpt.turnId } } ?? 0
  }

  func exampleReview(for encounter: Encounter) -> CurrentReview {
    guard let run = encounter.previewRun else { return CurrentReview() }
    let lines = turns
    let callLines = callTurns(for: encounter)
    let recorded = zip(callLines.dropFirst(firstLine(for: encounter)), run.offsets).map { turn, ms in
      SpokenTurn(
        id: turn.id, speaker: turn.speaker, text: turn.text, finality: turn.finality,
        delivery: turn.delivery, startMs: ms, interrupted: false)
    }
    let complete = !encounter.isReplay && !run.interrupted && recorded.count == callLines.count
    func evidence(_ index: Int) -> Evidence {
      Evidence(turnId: lines[index].id, quote: lines[index].text)
    }
    func moment(_ index: Int, _ title: String, _ explanation: String) -> Moment {
      let position = recorded.firstIndex { $0.id == lines[index].id }
      return Moment(
        id: key + "-moment-" + String(index), title: title, explanation: explanation,
        atMs: position.map { recorded[$0].startMs } ?? 0,
        turnIds: recorded.dropFirst(max(0, (position ?? 0) - 1)).prefix(3).map(\.id),
        excerpt: evidence(index))
    }
    let criteria =
      isExam
      ? ["Invited the patient’s concern", "Acknowledged the concern", "Confirmed the next step"]
      : objectives
    let statuses: [String]
    let explanations: [String]
    let citations: [[Int]]
    let moments: [Moment]
    let summary: String
    var nextStep: String?
    if key == "mara" {
      statuses = ["demonstrated", "partly_demonstrated", "not_observed"]
      explanations = [
        "Invited Mara to describe her routine.",
        "Asked about changes, but the routine stayed unclear.",
        "No summary was offered for Mara to confirm.",
      ]
      citations = [[1], [3, 4], []]
      moments = [
        moment(
          1, "Invites Mara to explain", "An open question gives Mara room to describe her morning."),
        moment(
          2, "Leaves “usually” unexplored",
          "Ask what a typical week looks like to clarify what “usually” means."),
        moment(
          4, "Learns what changes the routine",
          "Mara mentions early shifts. Ask how the rest of that morning unfolds."),
        moment(
          5, "Checks their understanding",
          "Summarize the routine in your own words and invite Mara to correct it."),
      ]
      summary =
        "You asked Mara to walk you through a morning. She described rushing out the door on early shifts."
      nextStep = "When Mara mentions rushing out the door, ask her to walk you through that morning."
    } else if isExam {
      statuses = ["demonstrated", "demonstrated", "partly_demonstrated"]
      explanations = [
        "Invited Eva to share what was on her mind.", "Recognized how uncertain Eva felt.",
        "Suggested a next step without checking Eva’s understanding.",
      ]
      citations = [[1], [3], [5]]
      moments = []
      summary =
        "You invited Eva to share her concern, acknowledged her uncertainty and offered to write down her question."
      nextStep = "Ask Eva to describe the agreed next step in her own words."
    } else {
      statuses = ["demonstrated", "cannot_assess"]
      explanations = [
        "The learner invites the patient to describe their concern.",
        "This short exchange has insufficient evidence.",
      ]
      citations = [[1], []]
      moments = [
        moment(
          1, "Responding to the patient",
          "Listen to the patient’s concern before choosing your next question.")
      ]
      summary =
        "You asked “\(lines[1].text)” \(name.components(separatedBy: " ").first ?? name) replied “\(lines[2].text)”"
    }
    let results = criteria.enumerated().map { i, criterion in
      ObjectiveResult(
        objectiveId: key + "-objective-" + String(i), label: criterion,
        status: statuses[i], explanation: explanations[i], evidence: citations[i].map(evidence))
    }
    let points = statuses.reduce(0.0) {
      $0 + ($1 == "demonstrated" ? 1 : $1 == "partly_demonstrated" ? 0.5 : 0)
    }
    let percent = Int(
      (100 * points / Double(statuses.filter { $0 != "cannot_assess" }.count)).rounded())
    let reached = Set(recorded.map(\.id))
    let availableMoments =
      encounter.isReplay ? [] : moments.filter { reached.contains($0.excerpt.turnId) }
    let assessment = Assessment(
      transcriptRevision: 1, summary: complete ? summary : "", objectives: complete ? results : [],
      moments: availableMoments,
      rating: complete
        ? Rating(
          percent: percent, label: key == "mara" ? "Developing" : isExam ? "Strong" : "Demonstrated"
        ) : nil, nextStep: complete ? nextStep : nil)
    let attempt = Attempt(
      id: encounter.id, patientName: name, phase: "ended", transcriptStatus: "complete",
      reviewStatus: complete ? "available" : "unavailable",
      durationMs: run.durationMs ?? run.elapsed(),
      transcriptRevision: 1,
      outcome: run.interrupted ? "interrupted" : "ended_by_student", reviewReason: nil)
    return CurrentReview(
      attempt: attempt, review: complete || !availableMoments.isEmpty ? assessment : nil,
      transcript: Transcript(revision: 1, turns: recorded),
      passed: complete && !encounter.isReplay ? !run.interrupted && percent >= 50 : nil)
  }
}

enum OfflinePreview {
  static let cases: [PreviewCase] = [
    PreviewCase(
      key: "daniel", name: "Daniel Brooks", title: "Putting a patient at ease",
      brief:
        "Daniel feels uneasy about his first appointment. Ask what is on his mind.",
      topic: "Building rapport", lessonTitle: "General practice", age: 32, minutes: 4,
      objectives: ["Invite him to say what’s on his mind.", "Acknowledge Daniel’s concern."],
      dialogue: [
        "I haven’t done this before.", "What worries you most about the appointment?",
        "I don’t really know what to expect.",
      ]),
    PreviewCase(
      key: "leyla", name: "Leyla Demir", title: "Explaining next steps",
      brief:
        "Leyla wants to know what happens after her appointment.",
      topic: "Explaining care", lessonTitle: "General practice", age: 55, minutes: 5,
      objectives: ["Ask what Leyla would like clarified.", "Check her understanding."],
      dialogue: [
        "I’m not sure what happens after today.", "Which part would you like to go over together?",
        "How I’ll hear about the follow-up.",
      ]),
    PreviewCase(
      key: "mara", name: "Mara Weber", title: "Understanding the patient’s routine",
      brief: "Her mornings vary. Ask about a typical day and what changes when she’s busy.",
      topic: "Exploring routines", lessonTitle: "Chronic disease care", age: 46, minutes: 4,
      objectives: [
        "Ask about a typical morning.", "Clarify what changes on busy days.",
        "Summarize what you heard.",
      ],
      dialogue: [
        "Usually I take it in the morning.", "Could you walk me through a typical morning?",
        "Usually.", "Do things change on busy days?", "On an early shift I’m rushing out the door.",
        "Did I understand that right?", "I think so.",
      ]),
    PreviewCase(
      key: "jonas", name: "Jonas Fischer", title: "Calling after discharge",
      brief:
        "Jonas has questions about getting settled at home.",
      topic: "Explaining care", lessonTitle: "Follow-up care", age: 67, minutes: 6,
      objectives: [
        "Ask what has been difficult since coming home.", "Check his understanding of follow-up.",
      ],
      dialogue: [
        "There’s been a lot to take in since I got home.",
        "What has been the hardest part for you?", "Keeping track of who I’m supposed to call.",
      ]),
    PreviewCase(
      key: "eva", name: "Eva Park", title: "Final patient call",
      brief: "Begin a conversation with Eva and respond to the concern she brings to the call.",
      topic: "Final exam", lessonTitle: "Follow-up care", age: 40, minutes: 5, objectives: [],
      dialogue: [
        "There was something I wanted to ask before we finish.", "Of course. What’s on your mind?",
        "I’m unsure what the next step is.", "That uncertainty sounds frustrating.",
        "Yes. Who should I speak to?", "Let’s write down your question for the follow-up.",
      ]),
  ]

  static let lessons: [Course.LessonLayout] = [
    (title: "General practice", description: "Learn to build rapport and explain what happens next so patients can take part in their care. Before this lesson, know how to introduce yourself and ask an open question."),
    (title: "Chronic disease care", description: "Learn to explore a patient’s daily routines and summarize what you hear so you can understand how care fits into everyday life. Review open questions and follow-up questions first."),
    (title: "Follow-up care", description: "Learn to discuss follow-up in a way patients can understand and act on at home. Before this lesson, know how to listen for concerns and explain a next step in everyday language."),
  ].compactMap { lesson in
    let stepIDs = cases.filter { $0.lessonTitle == lesson.title }.map { $0.step.id }
    guard let id = stepIDs.first else { return nil }
    return Course.LessonLayout(id: id, title: lesson.title, description: lesson.description, stepIds: stepIDs)
  }

  static let versionId = "bundled-preview-v1"
  static func scenario(for step: LearningStep) -> PreviewCase? {
    cases.first { $0.step.id == step.id }
  }
}
