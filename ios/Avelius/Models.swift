import Foundation

struct LearningPath: Codable, Equatable {
  let versionId: String
  let title: String
  let steps: [LearningStep]
}
struct ClinicalSection: Identifiable {
  let id, title: String
  var steps: [LearningStep]
  var completed: Int { steps.filter { $0.status == "completed" }.count }
  var available: Bool { steps.first?.canStart == true }
}

extension LearningPath {
  var sections: [ClinicalSection] {
    var result: [ClinicalSection] = []
    for step in steps {
      let area = step.clinicalArea ?? "General practice"
      if result.last?.title == area {
        result[result.count - 1].steps.append(step)
      } else {
        result.append(ClinicalSection(id: step.id, title: area, steps: [step]))
      }
    }
    return result
  }
}

struct LearningStep: Codable, Identifiable, Equatable {
  let id, kind, title, topic, patientName, portraitKey, brief: String
  var status: String
  let ageYears: Int?
  let estimatedMinutes: Int
  var callName: String { isExam ? "Unknown patient" : patientName }
  var callTitle: String { isExam ? "Final patient call" : title }
  var callBrief: String {
    isExam ? "Introduce yourself and let the patient tell you what brought them here." : brief
  }
  var patientSubtitle: String {
    if isExam { return "Simulated patient" }
    return ageYears.map { String($0) + " years old · Simulated patient" } ?? "Simulated patient"
  }
  let objectives: [String]
  var canStart: Bool
  var latestAttemptId: String?
  let briefPresentation: String?
  var clinicalArea: String? = nil
  var isExam: Bool { kind == "exam" }
}
struct PathResponse: Decodable { let path: LearningPath? }
struct Attempt: Decodable, Identifiable {
  let id, patientName, phase, transcriptStatus, reviewStatus: String
  let durationMs, transcriptRevision: Int
  let outcome, reviewReason: String?
}
struct AttemptDetail: Decodable {
  let attempt: Attempt
  let review: Assessment?
}
struct Transcript: Decodable {
  let revision: Int
  let turns: [SpokenTurn]
}
struct SpokenTurn: Decodable, Identifiable {
  let id, speaker, text, finality, delivery: String
  let startMs: Int
  let interrupted: Bool
}
struct Assessment: Decodable {
  let transcriptRevision: Int
  let summary: String
  let objectives: [ObjectiveResult]
  let moments: [Moment]
  let rating: Rating?
  var nextStep: String? = nil
}
extension Assessment {
  private enum CodingKeys: String, CodingKey {
    case transcriptRevision, summary, objectives, moments, rating, scorePercent, nextStep
  }
  init(from decoder: Decoder) throws {
    let data = try decoder.container(keyedBy: CodingKeys.self)
    transcriptRevision = try data.decode(Int.self, forKey: .transcriptRevision)
    summary = try data.decode(String.self, forKey: .summary)
    objectives = try data.decode([ObjectiveResult].self, forKey: .objectives)
    moments = try data.decode([Moment].self, forKey: .moments)
    nextStep = try data.decodeIfPresent(String.self, forKey: .nextStep)
    if let score = try data.decodeIfPresent(Int.self, forKey: .scorePercent) {
      rating = Rating(
        percent: score,
        label: try data.decodeIfPresent(String.self, forKey: .rating) ?? "Objective score")
    } else if (try? data.decode(String.self, forKey: .rating)) != nil {
      rating = nil
    } else {
      rating = try data.decodeIfPresent(Rating.self, forKey: .rating)
    }
  }
}
struct Rating: Decodable {
  let percent: Int
  let label: String
}
struct ObjectiveResult: Decodable, Identifiable {
  let objectiveId, label, status, explanation: String
  let evidence: [Evidence]
  var id: String { objectiveId }
  var statusLabel: String { status.replacingOccurrences(of: "_", with: " ").capitalizedSentence }
}
struct Evidence: Codable { let turnId, quote: String }
struct Moment: Codable, Identifiable {
  let id, title, explanation: String
  let atMs: Int
  let turnIds: [String]
  let excerpt: Evidence
}
struct JoinCredential: Decodable {
  let transport: String
  let conversationToken: String?
  let ticket, mediaPath: String?
}
struct Encounter: Codable {
  let id, version: String
  let step: LearningStep
  var parent: String?
  var moment: Moment?
  var parentRevision: Int?
  var replayCue: String?
  var isPreview = false
  var previewRun: PreviewRun?
  var isReplay: Bool { parent != nil }
  var heading: String { isReplay ? "Replay call" : step.isExam ? "Exam call" : "Practice call" }
}
/// A navigation entry keeps the original review available throughout an interactive pop.
enum LearnerPage: Hashable {
  case brief(String)
  case review(Encounter)

  private var identity: String {
    switch self {
    case .brief(let id): "brief/" + id
    case .review(let attempt): "review/" + attempt.id
    }
  }

  static func == (lhs: Self, rhs: Self) -> Bool { lhs.identity == rhs.identity }
  func hash(into hasher: inout Hasher) { hasher.combine(identity) }
}

enum Destination {
  case learn
  case brief(String)
  case call(Encounter)
  case review(Encounter)
}
func clockText(_ milliseconds: Int) -> String {
  let seconds = max(0, milliseconds / 1000)
  return String(format: "%02d:%02d", seconds / 60, seconds % 60)
}

extension String {
  var capitalizedSentence: String { prefix(1).uppercased() + dropFirst() }
}
