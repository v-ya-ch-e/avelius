import Foundation

/// Fictional examples for exploring the learner screens before a path is published.
struct PreviewCase {
  let key, name, title, brief: String
  let age, minutes: Int
  let status: String
  let objectives: [String]
  let dialogue: [String]  // Alternating patient and learner lines.
  var isExam: Bool { key == "eva" }

  var step: LearningStep {
    LearningStep(
      id: "preview-" + key, kind: isExam ? "exam" : "practice",
      title: title, topic: "Patient conversations", patientName: name, portraitKey: key,
      brief: brief, status: status, ageYears: age,
      estimatedMinutes: minutes, objectives: isExam ? [] : objectives, canStart: true,
      latestAttemptId: nil, briefPresentation: key == "mara" || isExam ? "page" : "sheet")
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

  func exampleReview(for encounter: Encounter) -> CurrentReview {
    let lines = turns
    if encounter.isReplay, let id = encounter.moment?.excerpt.turnId,
      let start = lines.firstIndex(where: { $0.id == id })
    {
      let excerpt = Array(lines[start...])
      let attempt = Attempt(
        id: encounter.id, patientName: name, phase: "ended",
        transcriptStatus: "complete", reviewStatus: "unavailable",
        durationMs: (excerpt.last?.startMs ?? 0) - lines[start].startMs + 5000,
        transcriptRevision: 1, outcome: "ended_by_student", reviewReason: nil)
      return CurrentReview(
        attempt: attempt, review: nil,
        transcript: Transcript(
          revision: 1,
          turns: excerpt.map { turn in
            SpokenTurn(
              id: turn.id, speaker: turn.speaker, text: turn.text, finality: turn.finality,
              delivery: turn.delivery, startMs: turn.startMs - lines[start].startMs,
              interrupted: turn.interrupted)
          }))
    }
    func evidence(_ index: Int) -> Evidence {
      Evidence(turnId: lines[index].id, quote: lines[index].text)
    }
    func moment(_ index: Int, _ title: String, _ explanation: String) -> Moment {
      Moment(
        id: key + "-moment-" + String(index), title: title, explanation: explanation,
        atMs: lines[index].startMs,
        turnIds: Array(lines[max(0, index - 1)...min(lines.count - 1, index + 1)].map(\.id)),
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
        "You opened up the conversation. Ask for a concrete example on a busy day and summarize what you heard."
    } else if isExam {
      statuses = ["demonstrated", "demonstrated", "partly_demonstrated"]
      explanations = [
        "Invited Eva to share what was on her mind.", "Recognized how uncertain Eva felt.",
        "Suggested a next step without checking Eva’s understanding.",
      ]
      citations = [[1], [3], [5]]
      moments = []
      summary =
        "You gave Eva room to explain. Next time, confirm the agreed next step before ending the call."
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
        "The learner gives the patient room to explain. This short exchange covers one practice objective."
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
    let assessment = Assessment(
      transcriptRevision: 1, summary: summary, objectives: results, moments: moments,
      rating: Rating(
        percent: percent, label: key == "mara" ? "Developing" : isExam ? "Strong" : "Demonstrated"))
    let attempt = Attempt(
      id: encounter.id, patientName: name, phase: "ended", transcriptStatus: "complete",
      reviewStatus: "available", durationMs: (lines.last?.startMs ?? 0) + 5000,
      transcriptRevision: 1,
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
        "Daniel feels uneasy about his first appointment. Ask what is on his mind.",
      age: 32, minutes: 4, status: "completed",
      objectives: ["Invite him to say what’s on his mind.", "Acknowledge Daniel’s concern."],
      dialogue: [
        "I haven’t done this before.", "What worries you most about the appointment?",
        "I don’t really know what to expect.",
      ]),
    PreviewCase(
      key: "leyla", name: "Leyla Demir", title: "Explaining next steps",
      brief:
        "Leyla wants to know what happens after her appointment.",
      age: 55, minutes: 5, status: "completed",
      objectives: ["Ask what Leyla would like clarified.", "Check her understanding."],
      dialogue: [
        "I’m not sure what happens after today.", "Which part would you like to go over together?",
        "How I’ll hear about the follow-up.",
      ]),
    PreviewCase(
      key: "mara", name: "Mara Weber", title: "Understanding the patient’s routine",
      brief: "Her mornings vary. Ask about a typical day and what changes when she’s busy.",
      age: 46, minutes: 4, status: "current",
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
      age: 67, minutes: 6, status: "upcoming",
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
      age: 40, minutes: 5, status: "upcoming", objectives: [],
      dialogue: [
        "There was something I wanted to ask before we finish.", "Of course. What’s on your mind?",
        "I’m unsure what the next step is.", "That uncertainty sounds frustrating.",
        "Yes. Who should I speak to?", "Let’s write down your question for the follow-up.",
      ]),
  ]

  static let path = LearningPath(
    versionId: "bundled-preview-v1", title: "Conversation skills", steps: cases.map(\.step))
  static func scenario(for step: LearningStep) -> PreviewCase? {
    cases.first { $0.step.id == step.id }
  }
}
