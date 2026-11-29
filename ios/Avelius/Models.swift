import Foundation

struct RegistrationPasswordRequirements {
  static let minimum = 8
  private static let canonicalComposition = StringTransform("NFC")

  let meetsMinimum: Bool
  let hasLetter: Bool
  let hasDigit: Bool
  var isValid: Bool { meetsMinimum && hasLetter && hasDigit }

  init(_ password: String) {
    let normalized = password.applyingTransform(Self.canonicalComposition, reverse: false)
      ?? password.precomposedStringWithCanonicalMapping
    let scalars = normalized.unicodeScalars
    meetsMinimum = scalars.count >= Self.minimum
    hasLetter = scalars.contains { scalar in
      switch scalar.properties.generalCategory {
      case .uppercaseLetter, .lowercaseLetter, .titlecaseLetter, .modifierLetter, .otherLetter: true
      default: false
      }
    }
    hasDigit = scalars.contains { $0.properties.generalCategory == .decimalNumber }
  }
}

struct Course: Equatable {
  struct LessonLayout: Decodable, Equatable, Identifiable {
    let id, title: String
    let description: String?
    let stepIds: [String]
  }
  let versionId: String
  let title: String
  let steps: [LearningStep]
  let lessons: [Lesson]

  init(versionId: String, title: String, steps: [LearningStep], layout: [LessonLayout]? = nil) {
    self.versionId = versionId
    self.title = title
    self.steps = steps
    if let layout {
      let byID = Dictionary(uniqueKeysWithValues: steps.map { ($0.id, $0) })
      lessons = layout.map { lesson in
        Lesson(id: lesson.id, title: lesson.title, description: lesson.description,
               steps: lesson.stepIds.compactMap { byID[$0] })
      }
      return
    }
    var result: [Lesson] = []
    for step in steps {
      let title = step.lessonTitle ?? "General practice"
      if result.last?.title == title {
        result[result.count - 1].steps.append(step)
      } else {
        result.append(Lesson(id: step.id, title: title, description: nil, steps: [step]))
      }
    }
    lessons = result
  }

  func lessonIndex(selecting lessonID: String?) -> Int? {
    lessons.firstIndex { $0.id == lessonID }
      ?? lessons.firstIndex { $0.completed < $0.steps.count }
      ?? lessons.indices.last
  }
}
struct Lesson: Equatable, Identifiable {
  let id, title: String
  let description: String?
  var steps: [LearningStep]
  var completed: Int { steps.filter { $0.status == "completed" }.count }
}

struct LearningStep: Codable, Identifiable, Equatable {
  let id, kind, title, patientName, portraitKey, brief: String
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
  var lessonTitle: String? = nil
  var isExam: Bool { kind == "exam" }
}

enum LearnerPortraitAssets {
  private static let classicNames: Set<String> = ["daniel", "leyla", "mara", "jonas", "eva"]
  private static let keyCharacters = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyz0123456789-_")

  static func url(for key: String, in bundle: Bundle = .main) -> URL? {
    let classicName = key.hasSuffix("-v1") ? String(key.dropLast(3)) : key
    if classicNames.contains(classicName) {
      return bundle.url(forResource: classicName, withExtension: "png", subdirectory: "assets")
    }
    guard !key.isEmpty, key.unicodeScalars.allSatisfy(keyCharacters.contains) else { return nil }
    return bundle.url(forResource: key, withExtension: "webp", subdirectory: "portraits")
  }
}

struct Attempt: Decodable, Identifiable {
  let id, patientName, phase, transcriptStatus, reviewStatus: String
  let durationMs, transcriptRevision: Int
  let outcome, reviewReason: String?
  var completedObjectives: Bool { phase == "ended" && outcome == "objectives_completed" }
}
struct AttemptDetail: Decodable {
  let attempt: Attempt
  let review: Assessment?
  let passed: Bool?
  let recap: AttemptRecap?

  func pendingRecap(for attemptID: String) -> String? {
    guard attempt.id == attemptID, attempt.phase == "ended",
      ["preparing", "failed"].contains(attempt.reviewStatus),
      let recap, recap.transcriptRevision == attempt.transcriptRevision
    else { return nil }
    let summary = recap.summary.trimmingCharacters(in: .whitespacesAndNewlines)
    return summary.isEmpty ? nil : summary
  }
}
struct AttemptRecap: Decodable {
  let transcriptRevision: Int
  let summary: String
}
struct PracticeProgress: Decodable {
  let revision: Int
  let objectives: [PracticeObjective]

  func changes(since previous: PracticeProgress?) -> [PracticeObjective] {
    guard revision >= (previous?.revision ?? 0) else { return [] }
    return objectives.filter { objective in
      let oldStatus = previous?.objectives.first(where: { $0.id == objective.id })?.status
      return objective.status != (oldStatus ?? .pending)
    }
  }
}
struct PracticeObjective: Decodable, Identifiable {
  enum Status: String, Decodable {
    case pending, partlyDemonstrated = "partly_demonstrated", demonstrated
  }

  let id, label: String
  let status: Status
}
struct Transcript: Decodable {
  let revision: Int
  let turns: [SpokenTurn]
}
struct Caption: Identifiable {
  let id, speaker: String
  var text: String
  let start: Int

  static func receive(_ caption: Caption, in captions: inout [Caption]) {
    if let index = captions.firstIndex(where: { $0.id == caption.id }) {
      captions[index].text = caption.text
    } else {
      let index = captions.firstIndex { ($0.start, $0.id) > (caption.start, caption.id) }
      captions.insert(caption, at: index ?? captions.endIndex)
    }
  }
}
struct SpokenTurn: Decodable, Identifiable {
  let id, speaker, text, finality, delivery: String
  let startMs: Int
  let interrupted: Bool
}
struct TranscriptGroup: Identifiable {
  struct Fragment {
    let turn: SpokenTurn
    let text: String

    init(_ turn: SpokenTurn) {
      self.turn = turn
      text = turn.text
        .replacingOccurrences(
          of: #"\s*(?i:\[(?:click(?:ing)?|background noise|noise|static|silence)\s*(?:\]|$))\s*"#,
          with: " ", options: .regularExpression)
        .replacingOccurrences(of: #"^\s*(?:[,.;:!?…]+(?=\s|$)\s*)+"#, with: "", options: .regularExpression)
        .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var joinsAdjacentSpeech: Bool {
      !text.isEmpty && !turn.interrupted && turn.finality == "final"
        && ["played", "captured", "sample"].contains(turn.delivery)
    }

    func emphasis(for evidence: Evidence?) -> Range<String.Index>? {
      guard let evidence, evidence.turnId == turn.id, !evidence.quote.isEmpty,
        turn.text.range(of: evidence.quote, options: .literal) != nil
      else { return nil }
      return text.range(of: evidence.quote, options: .literal)
    }
  }

  private(set) var fragments: [Fragment]
  var first: SpokenTurn { fragments[0].turn }
  var id: String { first.id }

  private init(_ first: Fragment) { fragments = [first] }

  func contains(_ turnID: String) -> Bool { fragments.contains { $0.turn.id == turnID } }

  static func make(from turns: [SpokenTurn], retaining evidenceID: String? = nil) -> [Self] {
    // Older saved turns have start times but no end offsets. Allow a short
    // interval between fragment starts so one sentence can share a card.
    let adjacentStartsMs = 6_000
    var groups: [Self] = []
    var previous: Fragment?
    for turn in turns {
      let fragment = Fragment(turn)
      if fragment.text.isEmpty && turn.id != evidenceID {
        previous = nil
        continue
      }
      if let previous, previous.joinsAdjacentSpeech, fragment.joinsAdjacentSpeech,
        previous.turn.speaker == turn.speaker, previous.turn.delivery == turn.delivery,
        turn.startMs >= previous.turn.startMs, turn.startMs - previous.turn.startMs <= adjacentStartsMs
      {
        groups[groups.count - 1].fragments.append(fragment)
      } else {
        groups.append(Self(fragment))
      }
      previous = fragment
    }
    return groups
  }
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
    } else {
      rating = nil
    }
  }
}
struct Rating {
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
  let ticket, mediaPath: String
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
  var supportsLiveProgress: Bool { !isPreview && !isReplay && !step.isExam && !step.objectives.isEmpty }
  var heading: String { isReplay ? "Replay call" : step.isExam ? "Exam call" : "Practice call" }
}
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
