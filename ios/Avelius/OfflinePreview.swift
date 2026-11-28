import Foundation

/// Fictional examples for exploring the learner screens before a path is published.
struct PreviewCase {
  let key, name, title, brief: String
  let minutes: Int
  let status: String
  let objectives: [String]
  let dialogue: [String]  // Alternating patient and learner lines.
  var isExam: Bool { key == "eva" }

  var step: LearningStep {
    LearningStep(
      id: "preview-" + key, kind: isExam ? "exam" : "practice",
      title: title, topic: "Patient conversations", patientName: name, portraitKey: key,
      brief: brief, status: status, ageYears: key == "mara" ? 46 : nil,
      estimatedMinutes: minutes, objectives: isExam ? [] : objectives, canStart: true,
      latestAttemptId: nil, briefPresentation: key == "mara" || isExam ? "page" : "sheet",
      completionView: key == "mara" || isExam ? "summary" : "completion")
  }

  var turns: [SpokenTurn] {
    dialogue.enumerated().map { i, line in
      SpokenTurn(
        id: key + "-line-" + String(i), speaker: i.isMultiple(of: 2) ? "patient" : "student",
        text: line, finality: "final", delivery: "sample", startMs: i * 5000, interrupted: false)
    }
  }

  func exampleReview(for encounter: Encounter) -> CurrentReview {
    let lines = turns
    let question = lines[1]
    let evidence = Evidence(turnId: question.id, quote: question.text)
    let moment = Moment(
      id: key + "-moment", title: "Responding to the patient",
      explanation:
        "Listen to the patient’s concern before choosing your next question.",
      atMs: question.startMs,
      turnIds: Array(lines.prefix(3).map(\.id)), excerpt: evidence)
    let criteria =
      isExam
      ? ["Invite the patient’s concern", "Acknowledge the concern", "Confirm the next step"]
      : objectives
    let results = criteria.enumerated().map { i, criterion in
      let demonstrated = i == 0
      return ObjectiveResult(
        objectiveId: key + "-objective-" + String(i), label: criterion,
        status: demonstrated ? "demonstrated" : "cannot_assess",
        explanation: demonstrated
          ? "The learner’s response addresses this objective."
          : "This short exchange has insufficient evidence.",
        evidence: demonstrated ? [evidence] : [])
    }
    let assessment = Assessment(
      transcriptRevision: 1,
      summary:
        "In this example, the learner gives the patient room to explain. Only objectives covered by the sample exchange are assessable.",
      objectives: results, moments: isExam ? [] : [moment],
      rating: Rating(percent: 100, label: "Demonstrated"))
    let attempt = Attempt(
      id: encounter.id, patientName: name, phase: "ended", transcriptStatus: "complete",
      reviewStatus: "available", durationMs: lines.last?.startMs ?? 0, transcriptRevision: 1,
      outcome: "ended_by_student", reviewReason: nil)
    return CurrentReview(
      attempt: attempt, review: assessment, transcript: Transcript(revision: 1, turns: lines))
  }
}

enum OfflinePreview {
  static let cases: [PreviewCase] = [
    PreviewCase(
      key: "daniel", name: "Daniel Brooks", title: "Putting a patient at ease",
      brief:
        "Daniel is worried about his first appointment. Help him feel comfortable explaining what is on his mind.",
      minutes: 4, status: "completed",
      objectives: ["Invite Daniel to share his concern.", "Acknowledge how he feels."],
      dialogue: [
        "I haven’t done this before.", "What worries you most about the appointment?",
        "I don’t really know what to expect.",
      ]),
    PreviewCase(
      key: "leyla", name: "Leyla Demir", title: "Explaining next steps",
      brief:
        "Leyla is unsure what happens after her appointment. Find out which next steps she wants to clarify.",
      minutes: 5, status: "completed",
      objectives: ["Ask what Leyla would like clarified.", "Check her understanding."],
      dialogue: [
        "I’m not sure what happens after today.", "Which part would you like to go over together?",
        "How I’ll hear about the follow-up.",
      ]),
    PreviewCase(
      key: "mara", name: "Mara Weber", title: "Understanding the patient’s routine",
      brief: "Explore how taking her daily medication fits into Mara’s working week.",
      minutes: 4, status: "current",
      objectives: [
        "Ask about a typical morning.", "Clarify what changes on busy days.",
        "Summarize what you heard.",
      ],
      dialogue: [
        "Usually I take it in the morning.", "Could you walk me through a typical morning?",
        "It depends on my shift. Some days I’m rushing out the door.",
      ]),
    PreviewCase(
      key: "jonas", name: "Jonas Fischer", title: "Calling after discharge",
      brief:
        "Jonas has recently come home. Ask how he is getting on and check what he understands about follow-up.",
      minutes: 6, status: "upcoming",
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
      minutes: 5, status: "upcoming", objectives: [],
      dialogue: [
        "There was something I wanted to ask before we finish.", "Of course. What’s on your mind?",
        "I’m unsure what the next step is.",
      ]),
  ]

  static let path = LearningPath(
    versionId: "bundled-preview-v1", title: "Conversation skills", steps: cases.map(\.step))
  static func scenario(for step: LearningStep) -> PreviewCase? {
    cases.first { $0.step.id == step.id }
  }
}
