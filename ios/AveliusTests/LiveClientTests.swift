import AVFoundation
import SwiftUI
import XCTest

@testable import Avelius

private final class HTTPContract: URLProtocol {
  static var handle: ((URLRequest) throws -> (Int, Data))?
  override class func canInit(with request: URLRequest) -> Bool { true }
  override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
  override func startLoading() {
    do {
      guard let handle = Self.handle else { throw URLError(.unknown) }
      let (code, data) = try handle(request)
      client?.urlProtocol(
        self,
        didReceive: HTTPURLResponse(
          url: request.url!, statusCode: code, httpVersion: "HTTP/1.1", headerFields: nil)!,
        cacheStoragePolicy: .notAllowed)
      client?.urlProtocol(self, didLoad: data)
      client?.urlProtocolDidFinishLoading(self)
    } catch { client?.urlProtocol(self, didFailWithError: error) }
  }
  override func stopLoading() {}
}
@MainActor final class LiveClientTests: XCTestCase {
  private func isolatedDefaults() -> UserDefaults {
    let name = "avelius.tests." + UUID().uuidString
    addTeardownBlock { UserDefaults.standard.removePersistentDomain(forName: name) }
    return UserDefaults(suiteName: name)!
  }
  private func testSession() -> Session {
    Session(api: fakeAPI(), defaults: isolatedDefaults())
  }
  private func fakeAPI() -> API {
    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [HTTPContract.self]
    return API(
      session: URLSession(configuration: config))
  }
  private func path(_ version: String) -> Data {
    let patients = ["Daniel Brooks", "Leyla Demir", "Mara Weber", "Jonas Fischer", "Eva Park"]
    let titles = [
      "Putting a patient at ease", "Explaining next steps", "Understanding the patient’s routine",
      "Calling after discharge", "Final patient call",
    ]
    let steps = patients.enumerated().map { i, name in
      [
        "id": "s" + String(i), "kind": i == 4 ? "exam" : "practice", "title": titles[i],
        "topic": "Daily routines", "patient_name": name, "age_years": 46,
        "portrait_key": name.components(separatedBy: " ")[0].lowercased(),
        "brief": "Explore the patient's daily medication routine and clarify uncertainty.",
        "estimated_minutes": [4, 5, 4, 6, 5][i],
        "objectives": [
          "Ask about a typical morning.", "Clarify what changes on busy days.",
          "Summarize what you heard.",
        ], "status": i < 2 ? "completed" : i == 2 ? "current" : "upcoming", "can_start": true,
      ] as [String: Any]
    }
    return try! JSONSerialization.data(withJSONObject: [
      "path": ["version_id": version, "title": "Conversation skills", "steps": steps]
    ])
  }
  override func tearDown() {
    HTTPContract.handle = nil
    super.tearDown()
  }
  func testPublishedPathReviewAndMediaUseTheVersionedContract() async throws {
    let url = try XCTUnwrap(Bundle(for: Self.self).url(forResource: "path", withExtension: "json"))
    let fixture = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
    func bytes(_ name: String) throws -> Data {
      try JSONSerialization.data(withJSONObject: XCTUnwrap(fixture[name]))
    }
    let publication = try API.decoder.decode(PublishedPath.self, from: bytes("path"))
    func token(_ role: String) throws -> String {
      let payload = try JSONSerialization.data(withJSONObject: [
        "sub": "ios-test-01", "role": role, "path_ids": [publication.pathId],
      ]).base64EncodedString()
      return "test." + payload + ".unsigned"
    }
    XCTAssertThrowsError(try LearnerAccess(token: token("educator"), path: ""))
    let access = try LearnerAccess(token: token("learner"), path: "")
    let api = fakeAPI().withAccess(access)
    let route = "/v2/paths/" + publication.pathId
    let pathData = try bytes("path")
    let progressData = try bytes("progress")
    HTTPContract.handle = { request in
      XCTAssertEqual(request.value(forHTTPHeaderField: "Authorization"), "Bearer " + access.token)
      if request.url?.path == route { return (200, pathData) }
      XCTAssertEqual(request.url?.path, route + "/progress")
      XCTAssertEqual(request.url?.query, "publication_id=" + (publication.publicationId ?? ""))
      return (200, progressData)
    }
    let result = try await api.learningPath()
    let path = try XCTUnwrap(result)
    XCTAssertEqual(path.versionId, publication.publicationId)
    XCTAssertEqual(path.steps.map(\.id), publication.steps.map(\.stepId))
    XCTAssertEqual(path.steps.first?.portraitKey, "mara")
    XCTAssertEqual(path.steps.first?.status, "current")
    XCTAssertEqual(path.steps.last?.objectives, [])
    let detail = try API.decoder.decode(AttemptDetail.self, from: bytes("studio_detail"))
    let transcript = try API.decoder.decode(Transcript.self, from: bytes("transcript"))
    let review = try API.decoder.decode(Assessment.self, from: bytes("review"))
    XCTAssertEqual(review.transcriptRevision, transcript.revision)
    XCTAssertEqual(review.rating?.percent, 100)
    XCTAssertEqual(detail.attempt.id, try API.decoder.decode(Attempt.self, from: bytes("attempt")).id)
    let join = try API.decoder.decode(JoinCredential.self, from: bytes("join"))
    XCTAssertEqual(join.transport, "avelius.media.v2")
    XCTAssertEqual(join.mediaPath, "/v2/attempts/" + detail.attempt.id + "/media")
    for route in ["https://example.invalid/v2/paths", "/v1/learn/path"] {
      do { _ = try await api.data(route); XCTFail("A bearer left its API namespace") }
      catch let error as ClientError { XCTAssertEqual(error.message, "Invalid endpoint.") }
    }
  }

  /// Run explicitly against the repository's seeded loopback fixture with simulator microphone permission.
  func testNativePlaybackAgainstLocalRelay() async throws {
    let env = ProcessInfo.processInfo.environment
    guard let cases = env["AVELIUS_LOCAL_CASES_PORT"].flatMap(UInt16.init),
      let encounters = env["AVELIUS_LOCAL_ENCOUNTERS_PORT"].flatMap(UInt16.init),
      let token = env["AVELIUS_LOCAL_FIXTURE_LEARNER"]
    else { throw XCTSkip("Requires the local Cases and Encounters fixture services.") }
    let access = try LearnerAccess(token: token, path: "")
    let host = "127.0.0.1"
    func request<T: Decodable>(_ port: UInt16, _ route: String, _ type: T.Type,
                               method: String = "GET", body: [String: String]? = nil) async throws -> T {
      let url = try XCTUnwrap(URL(string: "http://" + host + ":" + String(port) + route))
      var req = URLRequest(url: url, timeoutInterval: 10)
      req.httpMethod = method
      req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
      if let body {
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(UUID().uuidString, forHTTPHeaderField: "Idempotency-Key")
        req.httpBody = try JSONEncoder().encode(body)
      }
      let (data, response) = try await URLSession.shared.data(for: req)
      let http = try XCTUnwrap(response as? HTTPURLResponse)
      guard (200..<300).contains(http.statusCode) else { throw URLError(.badServerResponse) }
      return try API.decoder.decode(type, from: data)
    }
    let path = try await request(cases, "/v2/paths/" + access.pathID, PublishedPath.self)
    let step = try XCTUnwrap(path.steps.first)
    let version = try XCTUnwrap(path.publicationId)
    let attempt = try await request(encounters, "/v2/attempts", Attempt.self, method: "POST",
      body: ["path_id": access.pathID, "step_id": step.stepId, "expected_publication_id": version])
    let route = "/v2/attempts/" + attempt.id
    let join = try await request(encounters, route + "/join", JoinCredential.self, method: "POST")
    let origin = try XCTUnwrap(URL(string: "ws://" + host + ":" + String(encounters)))
    let relay = LiveMedia(output: PatientOutput(), origin: origin)
    relay.muted = true
    var heardTurn: String?
    relay.caption = { id, speaker, text in
      if speaker == "patient" && !text.isEmpty { heardTurn = id }
    }
    do {
      try await relay.connect(join, attempt: attempt.id)
      let timeout = ContinuousClock.now + .seconds(8)
      while heardTurn == nil && ContinuousClock.now < timeout {
        try await Task.sleep(for: .milliseconds(40))
      }
    } catch {
      await relay.stop()
      _ = try? await request(encounters, route + "/end", Attempt.self, method: "POST",
                             body: ["reason": "interrupted"])
      throw error
    }
    relay.silence()
    let ended = try await request(encounters, route + "/end", Attempt.self, method: "POST",
                                 body: ["reason": "ended_by_student"])
    await relay.stop()
    XCTAssertEqual(ended.id, attempt.id)
    let id = try XCTUnwrap(heardTurn, "The relay only releases the opening caption after native playout.")
    let transcript = try await request(encounters, route + "/transcript", Transcript.self)
    XCTAssertTrue(transcript.turns.contains { $0.id == id && !$0.text.isEmpty })
  }

  func testUpdatedBriefRequiresAcknowledgementAndActiveCallKeepsItsVersion() async throws {
    let model = testSession()
    let first = path("v1")
    let second = path("v2")
    HTTPContract.handle = { req in
      XCTAssertEqual(req.url?.path, "/v1/learn/path")
      XCTAssertEqual(req.url?.absoluteString, "https://doubleu.team/v1/learn/path")
      XCTAssertNil(req.value(forHTTPHeaderField: "Authorization"))
      return (200, first)
    }
    try await model.refresh()
    let step = try XCTUnwrap(model.path?.steps[2])
    model.brief(step)
    HTTPContract.handle = { _ in (200, second) }
    try await model.refresh()
    XCTAssertTrue(model.changedBrief)
    model.start(step)
    XCTAssertFalse(model.busy)
    model.acknowledge()
    XCTAssertFalse(model.changedBrief)
    let pinned = Encounter(id: "a", version: "v1", step: step)
    model.destination = .call(pinned)
    try await model.refresh()
    guard case .call(let active) = model.destination else {
      return XCTFail("Call lost its identity")
    }
    XCTAssertEqual(active.version, "v1")
  }
  func testReplayReturnsToOriginalAttempt() throws {
    let model = testSession()
    let path = try API.decoder.decode(PathResponse.self, from: path("v1")).path!
    let replay = Encounter(id: "replay", version: "v1", step: path.steps[2], parent: "original")
    model.original(replay)
    guard case .review(let original) = model.destination else {
      return XCTFail("Expected original review")
    }
    XCTAssertEqual(original.id, "original")
    XCTAssertFalse(original.isReplay)
  }
  func testInteractivePopPreservesOriginalSummaryAndIgnoresStaleGesture() throws {
    let model = testSession()
    let step = try XCTUnwrap(model.path?.steps.first)
    let replay = Encounter(id: "retry", version: "one", step: step, parent: "original")
    model.destination = .review(replay)
    let history = model.pages
    XCTAssertEqual(history.count, 2)
    model.pop(to: history)
    guard case .review(let stillOpen) = model.destination else { return XCTFail("Lost replay") }
    XCTAssertEqual(stillOpen.id, replay.id)
    model.pop(to: Array(history.dropLast()))
    guard case .review(let parent) = model.destination else { return XCTFail("Lost original") }
    XCTAssertEqual(parent.id, "original")
    model.pop(to: [])
    guard case .learn = model.destination else { return XCTFail("Expected learning path") }
    model.destination = .call(replay)
    model.pop(to: [])
    guard case .call = model.destination else { return XCTFail("Ended a call without confirmation") }
  }

  func testStopPollingWhenScreenCloses() async throws {
    let tick = expectation(description: "foreground refresh")
    var calls = 0
    let task = Task { @MainActor in
      await pollVisible(
        {
          calls += 1
          tick.fulfill()
        }, failed: { _ in XCTFail() })
    }
    await fulfillment(of: [tick], timeout: 2)
    task.cancel()
    await task.value
    XCTAssertEqual(calls, 1)
  }
  func testLearningScreensRenderWithBundledPortraits() async throws {
    let model = testSession()
    let published = try XCTUnwrap(try API.decoder.decode(PathResponse.self, from: path("v1")).path)
    model.path = published
    model.loaded = true
    for key in ["wordmark", "daniel", "leyla", "mara", "jonas", "eva", "orb"] {
      XCTAssertNotNil(
        Bundle.main.url(forResource: key, withExtension: "png", subdirectory: "assets"))
    }
    let step = published.steps[2]
    await attach(LearnView().environmentObject(model), "Learning path")
    await attach(BriefView(step: step).environmentObject(model), "Mara brief")
    await attach(
      CallView(encounter: Encounter(id: "a", version: "v1", step: step), voice: Voice())
        .environmentObject(model), "Call layout")
  }
  func testSupersededReviewClearsPriorTranscriptAndScore() {
    let first = Attempt(
      id: "a", patientName: "Mara", phase: "ended", transcriptStatus: "complete",
      reviewStatus: "available", durationMs: 1000, transcriptRevision: 1,
      outcome: "ended_by_student", reviewReason: nil)
    let corrected = Attempt(
      id: "a", patientName: "Mara", phase: "ended", transcriptStatus: "partial",
      reviewStatus: "preparing", durationMs: 1000, transcriptRevision: 2,
      outcome: "ended_by_student", reviewReason: nil)
    let review = Assessment(
      transcriptRevision: 1, summary: "Earlier exchange", objectives: [], moments: [],
      rating: Rating(percent: 50, label: "Developing"))
    var displayed = CurrentReview()
    displayed.apply(AttemptDetail(attempt: first, review: review))
    displayed.transcript = Transcript(revision: 1, turns: [])
    displayed.apply(AttemptDetail(attempt: corrected, review: review))
    XCTAssertNil(displayed.review)
    XCTAssertNil(displayed.transcript)
    XCTAssertEqual(displayed.attempt?.transcriptRevision, 2)
  }
  func testFivePatientPreviewSurvivesMissingRouteAndOfflineBriefBecomesPublished() async throws {
    let model = testSession()
    XCTAssertTrue(model.showingPreview)
    XCTAssertEqual(
      model.path?.steps.map(\.patientName),
      ["Daniel Brooks", "Leyla Demir", "Mara Weber", "Jonas Fischer", "Eva Park"])
    XCTAssertEqual(model.path?.steps.last?.objectives, [])
    let mara = try XCTUnwrap(model.path?.steps[2])
    model.brief(mara)
    for status in [404, 503] {
      HTTPContract.handle = { req in
        XCTAssertEqual(req.httpMethod, "GET")
        return (status, Data())
      }
      do {
        try await model.refresh()
        XCTFail("Expected unavailable path")
      } catch {}
      XCTAssertEqual(model.path?.steps.count, 5)
      XCTAssertTrue(model.showingPreview)
    }
    HTTPContract.handle = { _ in (200, Data(#"{"path":null}"#.utf8)) }
    try await model.refresh()
    XCTAssertTrue(model.showingPreview)
    let live = path("published")
    HTTPContract.handle = { _ in (200, live) }
    try await model.refresh()
    XCTAssertFalse(model.showingPreview)
    XCTAssertEqual(model.path?.versionId, "published")
    guard case .brief("s2") = model.destination else {
      return XCTFail("Expected the published Mara brief")
    }
    XCTAssertTrue(model.changedBrief)
    model.start(mara, expectedVersion: OfflinePreview.versionId)
    XCTAssertFalse(model.busy)
    model.acknowledge()
    XCTAssertFalse(model.changedBrief)
    HTTPContract.handle = { _ in (503, Data()) }
    do {
      try await model.refresh()
      XCTFail("Expected unavailable path")
    } catch {}
    XCTAssertEqual(model.path?.versionId, "published")
    XCTAssertFalse(model.showingPreview)
  }
  func testPreviewCallReviewAndReplayStayLocalAcrossRecovery() async throws {
    let model = testSession()
    let scenario = OfflinePreview.cases[2]
    HTTPContract.handle = { _ in
      XCTFail("A preview attempted an API write")
      throw URLError(.badURL)
    }
    model.brief(scenario.step)
    model.start(scenario.step)
    guard case .call(let sample) = model.destination, sample.isPreview else {
      return XCTFail("Expected sample call")
    }
    let published = path("live")
    HTTPContract.handle = { req in
      XCTAssertEqual(req.httpMethod, "GET")
      XCTAssertEqual(req.url?.path, "/v1/learn/path")
      return (200, published)
    }
    try await model.refresh()
    for _ in scenario.dialogue.dropFirst() { model.advancePreview(sample) }
    model.finish(sample)
    guard case .review(let review) = model.destination, review.isPreview else {
      return XCTFail("Expected sample review")
    }
    let result = scenario.exampleReview(for: review)
    let moment = try XCTUnwrap(result.review?.moments.first)
    XCTAssertTrue(
      result.transcript?.turns.contains(where: { $0.id == moment.excerpt.turnId }) == true)
    model.start(sample.step, parent: review, moment: moment, revision: 1)
    guard case .call(let replay) = model.destination, replay.isPreview else {
      return XCTFail("Expected local replay")
    }
    model.finish(replay)
    model.original(replay)
    guard case .review(let original) = model.destination else {
      return XCTFail("Expected original review")
    }
    XCTAssertEqual(original.id, sample.id)
    XCTAssertTrue(original.isPreview)
    model.learn()
    XCTAssertEqual(model.path?.versionId, "live")
  }
  func testOfflineLearnerScreensRenderFromFreshSession() async throws {
    let model = testSession()
    let step = try XCTUnwrap(model.path?.steps[2])
    await attach(LearnView().environmentObject(model), "Offline path")
    model.brief(step)
    await attach(BriefView(step: step).environmentObject(model), "Offline brief")
    model.start(step)
    guard case .call(let sample) = model.destination else { return XCTFail("Expected sample call") }
    await attach(
      CallView(encounter: sample, voice: model.voice).environmentObject(model),
      "Offline sample call")
    model.finish(sample)
    guard case .review(let finished) = model.destination else { return XCTFail("Expected summary") }
    await attach(ReviewView(encounter: finished).environmentObject(model), "Offline sample review")
  }
  func testPracticeExamAndReplaySummaryLayout() async throws {
    let model = testSession()
    let scenario = OfflinePreview.cases[2]
    let practice = Encounter(
      id: "practice", version: "preview", step: scenario.step, isPreview: true,
      previewRun: PreviewRun(offsets: scenario.turns.map(\.startMs), durationMs: 222000))
    let exam = Encounter(
      id: "exam", version: "preview", step: OfflinePreview.cases[4].step, isPreview: true,
      previewRun: PreviewRun(
        offsets: OfflinePreview.cases[4].turns.map(\.startMs), durationMs: 30000))
    let moment = try XCTUnwrap(scenario.exampleReview(for: practice).review?.moments.first)
    let replay = Encounter(
      id: "replay", version: practice.version, step: practice.step,
      parent: practice.id, moment: moment, parentRevision: 1, isPreview: true,
      previewRun: PreviewRun(offsets: [0], durationMs: 2000))
    for encounter in [practice, exam, replay] {
      let screen = ReviewView(encounter: encounter).environmentObject(model)
      await attach(screen, encounter.heading + " summary") { window in
        guard !encounter.step.isExam else { return }
        guard let scroll = self.scrollView(in: window) else {
          return XCTFail("Missing summary scroll view")
        }
        // Sample the primary action through its horizontal center, away from the rounded corners.
        let footerTop = scroll.convert(scroll.bounds, to: window).maxY
        let line = CGRect(x: 0, y: footerTop + 32, width: window.bounds.width, height: 1)
        let edge = self.brightPixels(window, in: line, above: 48)
        guard let first = edge.min(), let last = edge.max() else {
          return XCTFail("Missing retry action")
        }
        XCTAssertEqual(CGFloat(first), Theme.inset, accuracy: 3)
        XCTAssertEqual(window.bounds.width - CGFloat(last + 1), Theme.inset, accuracy: 3)
      }
    }
    await attach(
      ReviewView(encounter: practice).environmentObject(model)
        .environment(\.dynamicTypeSize, .accessibility2), "Practice summary large text")
  }
  func testVisiblePathPollObservesNextPublicationWithinTwoSeconds() async {
    let model = testSession()
    let first = path("one")
    let second = path("two")
    let updated = expectation(description: "Second committed publication")
    HTTPContract.handle = { _ in (200, first) }
    let task = Task { @MainActor in
      await pollVisible(
        {
          try await model.refresh()
          if model.path?.versionId == "one" { HTTPContract.handle = { _ in (200, second) } }
          if model.path?.versionId == "two" { updated.fulfill() }
        }, failed: { e in XCTFail(e.localizedDescription) })
    }
    await fulfillment(of: [updated], timeout: 2)
    task.cancel()
    await task.value
  }
  func testOrbTracksStereoPatientOutputAndReturnsToRest() async throws {
    let format = try XCTUnwrap(AVAudioFormat(standardFormatWithSampleRate: 48000, channels: 2))
    let buffer = try XCTUnwrap(AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 480))
    buffer.frameLength = 480
    let meter = PatientAudioMeter()
    let output = PatientOutput()
    let heard = expectation(description: "Audible speech reaches orb")
    let onset = ProcessInfo.processInfo.systemUptime
    meter.report = { db, _ in
      // A peak of 0.5 on the right only, during half of the 20 ms window, has RMS 0.25.
      XCTAssertEqual(db, 20 * log10(Float(0.25)), accuracy: 0.03)
      Task { @MainActor in
        output.receive(db, at: onset)
        heard.fulfill()
      }
    }
    for slice in 0..<2 {
      let samples = try XCTUnwrap(buffer.floatChannelData)
      for i in 0..<480 {
        samples[0][i] = 0
        samples[1][i] = slice == 0 ? 0.5 : 0
      }
      meter.didReceive(buffer)
    }
    await fulfillment(of: [heard], timeout: 1)
    XCTAssertEqual(output.frame(at: onset).level, 0)
    let peak = output.frame(at: onset + 0.085).level
    XCTAssertGreaterThan(peak, 0.6)
    let release = output.frame(at: onset + 0.24).level
    XCTAssertGreaterThan(release, 0)
    XCTAssertLessThan(release, peak)
    XCTAssertEqual(output.frame(at: onset + 1).level, 0)
    let beforeCutoff = ProcessInfo.processInfo.systemUptime
    output.receive(-15)
    output.reset()
    output.receive(-12, at: beforeCutoff)
    XCTAssertEqual(output.frame().level, 0)
    output.receive(-75)
    XCTAssertEqual(output.frame().level, 0)
  }

  func testPreviewPatientSpeechDrivesOrbAndStops() async throws {
    let speech = SampleSpeech()
    defer { speech.stop() }
    speech.play(OfflinePreview.cases[2].turns[0])
    await waitForSpeech(speech, above: 0.55)
    XCTAssertTrue(speech.issue.isEmpty, speech.issue)
    speech.stop()
    XCTAssertFalse(speech.active)
    XCTAssertEqual(speech.output.frame().level, 0)
    try await Task.sleep(for: .milliseconds(200))
    XCTAssertEqual(
      speech.output.frame().level, 0, "Queued meter readings must not restart the stopped orb")
  }

  func testEveryPreviewEndsOnItsOwnSummary() throws {
    let session = testSession()
    for scenario in OfflinePreview.cases {
      session.brief(scenario.step)
      session.start(scenario.step)
      guard case .call(let call) = session.destination else { return XCTFail("Expected call") }
      for _ in scenario.dialogue.dropFirst() { session.advancePreview(call) }
      session.finish(call)
      guard case .review(let result) = session.destination else {
        return XCTFail("Expected final summary for " + scenario.key)
      }
      XCTAssertEqual(result.id, call.id)
      let example = scenario.exampleReview(for: result)
      XCTAssertNotNil(example.review)
      if !scenario.isExam, let moment = example.review?.moments.first {
        session.start(scenario.step, parent: result, moment: moment, revision: 1)
        guard case .call(let replay) = session.destination else {
          return XCTFail("Expected replay")
        }
        session.finish(replay)
        guard case .review(let branch) = session.destination else {
          return XCTFail("Expected replay summary")
        }
        XCTAssertEqual(branch.parent, result.id)
        XCTAssertNotEqual(branch.id, result.id)
        XCTAssertEqual(
          scenario.exampleReview(for: branch).transcript?.turns.first?.id, moment.excerpt.turnId)
        session.original(branch)
        guard case .review(let original) = session.destination else {
          return XCTFail("Expected original summary")
        }
        XCTAssertEqual(original.id, call.id)
      }
      session.learn()
    }
  }

  func testProgressSurvivesRelaunchAndTracksOnlyReachedTurnsAndOriginals() async throws {
    let defaults = isolatedDefaults()
    let model = Session(api: fakeAPI(), defaults: defaults)
    let mara = OfflinePreview.cases[2]
    let eva = OfflinePreview.cases[4]
    XCTAssertEqual(model.path?.steps.filter { $0.status == "completed" }.count, 0)
    model.start(eva.step)
    guard case .call(let exam) = model.destination else { return XCTFail("Missing exam") }
    model.finish(exam)
    guard case .review(let result) = model.destination else {
      return XCTFail("Missing exam summary")
    }
    let short = eva.exampleReview(for: result)
    XCTAssertEqual(short.transcript?.turns.map(\.id), [eva.turns[0].id])
    XCTAssertNil(short.review?.rating)
    XCTAssertEqual(model.path?.steps[4].latestAttemptId, exam.id)
    XCTAssertNotEqual(model.path?.steps[4].status, "completed")
    model.learn()
    model.start(mara.step)
    guard case .call(let practice) = model.destination else { return XCTFail("Missing practice") }
    for _ in mara.dialogue { model.advancePreview(practice) }
    model.finish(practice)
    guard case .review(let parent) = model.destination else { return XCTFail("Missing summary") }
    let review = mara.exampleReview(for: parent)
    XCTAssertEqual(review.transcript?.turns.count, mara.dialogue.count)
    let chosen = try XCTUnwrap(review.review?.moments.last)
    model.start(mara.step, parent: parent, moment: chosen, revision: 1)
    guard case .call(let replay) = model.destination else { return XCTFail("Missing replay") }
    model.finish(replay)
    model.finish(replay)
    let reopened = Session(api: fakeAPI(), defaults: defaults)
    HTTPContract.handle = { _ in (200, Data(#"{"path":null}"#.utf8)) }
    try await reopened.refresh()
    XCTAssertEqual(
      reopened.path?.steps.filter { $0.status == "completed" }.map(\.id), [mara.step.id])
    reopened.openLastAttempt(try XCTUnwrap(reopened.path?.steps[2]))
    guard case .review(let restored) = reopened.destination else {
      return XCTFail("Missing saved review")
    }
    XCTAssertEqual(restored.id, parent.id)
    XCTAssertEqual(restored.previewRun?.offsets, parent.previewRun?.offsets)
    XCTAssertEqual(reopened.lastMoment(restored, revision: 1), chosen.id)
    XCTAssertEqual(reopened.replayCount(chosen, in: restored, revision: 1), 1)
    XCTAssertEqual(reopened.replayCount(chosen, in: restored, revision: 2), 0)
    let publication = path("published")
    HTTPContract.handle = { _ in (200, publication) }
    try await reopened.refresh()
    let live = Session(api: fakeAPI(), defaults: defaults)
    XCTAssertFalse(live.showingPreview)
    XCTAssertEqual(live.path?.steps[2].status, "current")
    HTTPContract.handle = { _ in (503, Data()) }
    do {
      try await live.refresh()
      XCTFail("Expected outage")
    } catch {}
    XCTAssertEqual(live.path?.versionId, "published")
  }
  func testServerProgressChangeWithinSamePublicationReplacesCachedProgress() async throws {
    let defaults = isolatedDefaults()
    let session = Session(api: fakeAPI(), defaults: defaults)
    let data = path("same")
    HTTPContract.handle = { _ in (200, data) }
    try await session.refresh()
    var wire = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
    var projection = try XCTUnwrap(wire["path"] as? [String: Any])
    var steps = try XCTUnwrap(projection["steps"] as? [[String: Any]])
    steps[2]["status"] = "completed"
    steps[2]["latest_attempt_id"] = "server-call"
    steps[3]["status"] = "current"
    projection["steps"] = steps
    wire["path"] = projection
    let updated = try JSONSerialization.data(withJSONObject: wire)
    HTTPContract.handle = { _ in (200, updated) }
    try await session.refresh()
    let reopened = Session(api: fakeAPI(), defaults: defaults)
    let mara = try XCTUnwrap(reopened.path?.steps[2])
    XCTAssertEqual(mara.status, "completed")
    XCTAssertEqual(reopened.path?.steps[3].status, "current")
    reopened.openLastAttempt(mara)
    guard case .review(let last) = reopened.destination else {
      return XCTFail("Missing live review")
    }
    XCTAssertEqual(last.id, "server-call")
    XCTAssertFalse(last.isPreview)
  }
  func testUnfinishedPreviewRestoresOnlyObservedActivity() throws {
    let defaults = isolatedDefaults()
    let model = Session(api: fakeAPI(), defaults: defaults)
    let scenario = OfflinePreview.cases[2]
    model.start(scenario.step)
    guard case .call(let call) = model.destination else { return XCTFail("Expected active call") }
    model.advancePreview(call)
    let reopened = Session(api: fakeAPI(), defaults: defaults)
    reopened.openLastAttempt(try XCTUnwrap(reopened.path?.steps[2]))
    guard case .review(let recovered) = reopened.destination else {
      return XCTFail("Missing interrupted review")
    }
    let review = scenario.exampleReview(for: recovered)
    XCTAssertEqual(review.transcript?.turns.map(\.id), Array(scenario.turns.prefix(2)).map(\.id))
    XCTAssertEqual(review.attempt?.outcome, "interrupted")
    XCTAssertNil(review.review?.rating)
    XCTAssertNotEqual(reopened.path?.steps[2].status, "completed")
  }

  func testEverySpokenPreviewTurnHasAudibleSamples() throws {
    for turn in OfflinePreview.cases.flatMap(\.turns).filter({ $0.speaker == "patient" }) {
      let url = try XCTUnwrap(
        Bundle.main.url(forResource: turn.id, withExtension: "m4a", subdirectory: "SampleAudio"))
      let envelope = try SampleEnvelope(url: url)
      XCTAssertGreaterThan(envelope.decibels.max() ?? -80, -30, turn.id)
      XCTAssertLessThan(envelope.decibels.min() ?? 0, -48, turn.id)
      XCTAssertEqual(envelope.level(at: 999), -80)
    }
  }

  func testAudiblePatientExpandsRenderedOrbAndStopRestoresSize() async {
    let speech = SampleSpeech()
    defer { speech.stop() }
    await attach(PatientOrb(output: speech.output, interrupted: false), "Patient orb after cutoff")
    { window in
      // This patch is outside the resting 84-point radius and inside a speaking orb.
      let patch = CGRect(x: window.bounds.midX + 87, y: window.bounds.midY, width: 4, height: 4)
      let rest = self.brightPixels(window, in: patch, above: 85)
      XCTAssertTrue(rest.isEmpty)
      speech.play(OfflinePreview.cases[2].turns[0])
      await self.waitForSpeech(speech, above: 0.65)
      try? await Task.sleep(for: .milliseconds(34))
      XCTAssertGreaterThan(self.brightPixels(window, in: patch, above: 85).count, 8)
      speech.stop()
      try? await Task.sleep(for: .milliseconds(80))
      XCTAssertEqual(self.brightPixels(window, in: patch, above: 85), rest)
    }
  }

  func testCaseBriefSheetAtStandardAndAccessibleTextSizes() async {
    let step = OfflinePreview.cases[0].step
    let sheet = CaseBriefSheet(
      step: step, sample: true, updated: false, close: {}, lastAttempt: {}, start: {})
    for (name, size) in [
      ("Case sheet", DynamicTypeSize.large), ("Case sheet large text", .accessibility2),
    ] {
      let presented = LearnView().environmentObject(testSession()).sheet(
        isPresented: .constant(true)
      ) {
        sheet.environment(\.dynamicTypeSize, size).preferredColorScheme(.dark)
      }
      await attach(presented, name, settle: .milliseconds(850)) { window in
        guard let shown = window.rootViewController?.presentedViewController,
          let controller = shown.sheetPresentationController
        else { return XCTFail("Missing case sheet") }
        XCTAssertEqual(controller.detents.count, 1)
        let height = shown.view.frame.height
        if !size.isAccessibilitySize {
          XCTAssertLessThan(height, window.bounds.height * 0.82)
          XCTAssertGreaterThan(height, 360)
        }
      }
    }
  }
  func testLearningPathScrollLeavesWordmarkAndProgressInPlace() async {
    let view = LearnView().environmentObject(testSession())
    await attach(view, "Path scrolled to progress") { window in
      guard let scroll = self.scrollView(in: window),
        scroll.contentSize.height > scroll.bounds.height
      else {
        return XCTFail("The five-patient path must scroll")
      }
      let scrollFrame = scroll.convert(scroll.bounds, to: window)
      let header = CGRect(x: 24, y: scrollFrame.minY - 44, width: 120, height: 30)
      XCTAssertGreaterThan(header.minY, 0)
      let patient = CGRect(x: 28, y: scrollFrame.minY + 45, width: 100, height: 90)
      let footer = CGRect(x: 36, y: scrollFrame.maxY + 11, width: 171, height: 23)
      let wordmark = self.brightPixels(window, in: header, above: 218)
      let progress = self.brightPixels(window, in: footer, above: 218)
      XCTAssertGreaterThan(wordmark.count, 280)
      XCTAssertGreaterThan(progress.count, 80)
      let firstPatient = self.pixels(window, in: patient)
      scroll.setContentOffset(
        CGPoint(x: 0, y: scroll.contentSize.height - scroll.bounds.height), animated: false)
      try? await Task.sleep(for: .milliseconds(120))
      XCTAssertGreaterThan(scroll.contentOffset.y, 40)
      // Glass refracts the moving content. The bright text glyphs must stay at the same coordinates.
      XCTAssertGreaterThan(
        Double(wordmark.intersection(self.brightPixels(window, in: header, above: 218)).count)
          / Double(max(1, wordmark.count)), 0.94)
      XCTAssertGreaterThan(
        Double(progress.intersection(self.brightPixels(window, in: footer, above: 218)).count)
          / Double(max(1, progress.count)), 0.94)
      XCTAssertNotEqual(firstPatient, self.pixels(window, in: patient))
    }
  }

  func testIdleOrbGradientMovesAndHonorsReduceMotion() async {
    for reduce in [false, true] {
      let orb = PatientOrbAnimation(output: PatientOutput(), reduceMotion: reduce)
      await attach(orb, reduce ? "Reduced motion orb" : "Idle orb") { window in
        let center = CGRect(
          x: window.bounds.midX - 45, y: window.bounds.midY - 45, width: 90, height: 90)
        let before = self.pixels(window, in: center)
        try? await Task.sleep(for: .milliseconds(550))
        let after = self.pixels(window, in: center)
        if reduce { XCTAssertEqual(before, after) } else { XCTAssertNotEqual(before, after) }
      }
    }
  }

  private func waitForSpeech(_ speech: SampleSpeech, above threshold: Double) async {
    let deadline = ContinuousClock.now.advanced(by: .seconds(5))
    while speech.output.frame().level < threshold && ContinuousClock.now < deadline && speech.active
    {
      try? await Task.sleep(for: .milliseconds(10))
    }
    XCTAssertGreaterThanOrEqual(speech.output.frame().level, threshold, speech.issue)
  }

  func testPulseContinuesBetweenSamplesAndThroughSustainedSpeech() {
    let output = PatientOutput()
    var speakingRadii: [Double] = []
    var previous = output.frame(at: 10)
    for tick in 0...240 {
      let time = 10 + Double(tick) / 120
      let before = output.frame(at: time)
      if tick.isMultiple(of: 6) {
        output.receive(-13, at: time)  // A steady voice level reported only every 50 ms.
      }
      let after = output.frame(at: time)
      XCTAssertEqual(after.scale, before.scale, accuracy: 0.00001)
      XCTAssertEqual(after.angle, before.angle, accuracy: 0.00001)
      if tick > 40 {
        speakingRadii.append(after.scale)
        XCTAssertLessThan(abs(after.scale - previous.scale), 0.012)
      }
      previous = after
    }
    XCTAssertGreaterThan(speakingRadii.max()! - speakingRadii.min()!, 0.15)
  }

  func testRenderedIdleOrbPassesThroughIntermediateRadii() async {
    let orb = PatientOrbAnimation(output: PatientOutput(), reduceMotion: false)
    await attach(orb, "Idle pulse") { window in
      let strip = CGRect(x: window.bounds.midX + 70, y: window.bounds.midY, width: 32, height: 1)
      var edges: [Int] = []
      for _ in 0..<26 {
        let pixels = self.brightPixels(window, in: strip, above: 75)
        guard let edge = pixels.max() else { return XCTFail("Missing orb edge") }
        edges.append(edge)
        try? await Task.sleep(for: .milliseconds(85))
      }
      XCTAssertGreaterThanOrEqual(Set(edges).count, 4)
      for (a, b) in zip(edges, edges.dropFirst()) {
        XCTAssertLessThanOrEqual(abs(b - a), 2, "Idle pulse skipped intermediate radii")
      }
    }
  }

  private func scrollView(in view: UIView) -> UIScrollView? {
    if let scroll = view as? UIScrollView { return scroll }
    return view.subviews.lazy.compactMap { self.scrollView(in: $0) }.first
  }

  private func brightPixels(_ window: UIWindow, in rect: CGRect, above threshold: UInt8) -> Set<Int>
  {
    guard let data = pixels(window, in: rect), let image = UIImage(data: data)?.cgImage else {
      XCTFail("Missing rendered image")
      return []
    }
    let count = image.width * image.height
    var samples = [UInt8](repeating: 0, count: count)
    samples.withUnsafeMutableBytes { bytes in
      let ctx = CGContext(
        data: bytes.baseAddress, width: image.width, height: image.height,
        bitsPerComponent: 8, bytesPerRow: image.width, space: CGColorSpaceCreateDeviceGray(),
        bitmapInfo: CGImageAlphaInfo.none.rawValue)!
      ctx.draw(image, in: CGRect(origin: .zero, size: rect.size))
    }
    return Set(samples.indices.filter { samples[$0] >= threshold })
  }
  private func pixels(_ window: UIWindow, in rect: CGRect) -> Data? {
    let format = UIGraphicsImageRendererFormat()
    format.scale = 1
    format.opaque = true
    let image = UIGraphicsImageRenderer(size: rect.size, format: format).image { renderer in
      renderer.cgContext.translateBy(x: -rect.minX, y: -rect.minY)
      window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
    }
    return image.pngData()
  }

  private func attach<V: View>(
    _ view: V, _ name: String, settle: Duration = .milliseconds(300),
    inspect: ((UIWindow) async -> Void)? = nil
  )
    async
  {
    var scene: UIWindowScene?
    let deadline = ContinuousClock.now.advanced(by: .seconds(5))
    repeat {
      scene = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        .first { $0.activationState == .foregroundActive }
      if scene != nil { break }
      try? await Task.sleep(for: .milliseconds(50))
    } while ContinuousClock.now < deadline
    guard let scene else { return XCTFail("Visual checks require an active foreground scene") }
    let previousKeyWindow = scene.keyWindow
    let window = UIWindow(windowScene: scene)
    let host = UIHostingController(
      rootView: ZStack {
        Theme.bg.ignoresSafeArea()
        // A standalone hosting controller does not inherit the app WindowGroup’s scene phase.
        view.environment(\.scenePhase, .active)
      }.foregroundStyle(Theme.text).preferredColorScheme(.dark))
    window.rootViewController = host
    window.overrideUserInterfaceStyle = .dark
    window.makeKeyAndVisible()
    host.view.setNeedsLayout()
    host.view.layoutIfNeeded()
    try? await Task.sleep(for: settle)
    if let inspect { await inspect(window) }
    let format = UIGraphicsImageRendererFormat()
    format.scale = 1
    format.opaque = true
    let image = UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in
      XCTAssertTrue(window.drawHierarchy(in: window.bounds, afterScreenUpdates: true))
    }
    window.isHidden = true
    previousKeyWindow?.makeKey()
    let attachment = XCTAttachment(image: image)
    attachment.name = name
    attachment.lifetime = .keepAlways
    add(attachment)
  }
}
