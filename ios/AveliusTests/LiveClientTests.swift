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
  private func fakeAPI() -> API {
    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [HTTPContract.self]
    return API(
      access: Access(origin: URL(string: "https://demo.invalid")!, token: "test-session"),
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
  func testUpdatedBriefRequiresAcknowledgementAndActiveCallKeepsItsVersion() async throws {
    let model = Session()
    model.api = fakeAPI()
    let first = path("v1")
    let second = path("v2")
    HTTPContract.handle = { req in
      XCTAssertEqual(req.url?.path, "/v1/learn/path")
      XCTAssertEqual(req.value(forHTTPHeaderField: "Authorization"), "Bearer test-session")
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
    let model = Session()
    let path = try API.decoder.decode(PathResponse.self, from: path("v1")).path!
    let replay = Encounter(id: "replay", version: "v1", step: path.steps[2], parent: "original")
    model.original(replay)
    guard case .review(let original) = model.destination else {
      return XCTFail("Expected original review")
    }
    XCTAssertEqual(original.id, "original")
    XCTAssertFalse(original.isReplay)
  }
  func testOriginRestrictionsAndStopPolling() async throws {
    for value in ["http://host", "https://user@host", "https://host/path", "https://host/#secret"] {
      XCTAssertThrowsError(try API.origin(value))
    }
    XCTAssertEqual(try API.origin("https://example.org").host, "example.org")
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
    let model = Session()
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
  func testVisiblePathPollObservesNextPublicationWithinTwoSeconds() async {
    let model = Session()
    model.api = fakeAPI()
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
  private func attach<V: View>(_ view: V, _ name: String) async {
    guard
      let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first
    else { return XCTFail("Missing scene") }
    let window = UIWindow(windowScene: scene)
    let host = UIHostingController(
      rootView: ZStack {
        Theme.bg.ignoresSafeArea()
        view
      }.foregroundStyle(Theme.text).preferredColorScheme(.dark))
    window.rootViewController = host
    window.overrideUserInterfaceStyle = .dark
    window.makeKeyAndVisible()
    host.view.setNeedsLayout()
    host.view.layoutIfNeeded()
    try? await Task.sleep(for: .milliseconds(300))
    let format = UIGraphicsImageRendererFormat()
    format.scale = 1
    format.opaque = true
    let image = UIGraphicsImageRenderer(bounds: window.bounds, format: format).image { _ in
      XCTAssertTrue(window.drawHierarchy(in: window.bounds, afterScreenUpdates: true))
    }
    window.isHidden = true
    let attachment = XCTAttachment(image: image)
    attachment.name = name
    attachment.lifetime = .keepAlways
    add(attachment)
  }
}
