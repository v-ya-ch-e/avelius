import Foundation

private enum Fixture {
  static let first = "00000000-0000-0000-0000-00000000000a"
  static let second = "00000000-0000-0000-0000-00000000000b"
  static let unpublished = "00000000-0000-0000-0000-00000000000c"
  static let ungranted = "00000000-0000-0000-0000-00000000000d"
  static let publication = "00000000-0000-0000-0000-00000000001b"
  static let step = "00000000-0000-0000-0000-00000000002b"
  static let token = credential([first.uppercased(), second, first, unpublished])

  static func credential(_ grants: [String]) -> String {
    let claims: [String: Any] = ["role": "learner", "sub": "fixture-learner", "path_ids": grants]
    let payload = try! JSONSerialization.data(withJSONObject: claims).base64EncodedString()
      .replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_")
      .replacingOccurrences(of: "=", with: "")
    return "fixture.\(payload).signature"
  }
}

private final class CourseProtocol: URLProtocol {
  override class func canInit(with request: URLRequest) -> Bool { true }
  override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
  override func stopLoading() {}

  override func startLoading() {
    let url = request.url!
    let status: Int
    let body: String
    if request.value(forHTTPHeaderField: "Authorization") != "Bearer " + Fixture.token {
      (status, body) = (401, "{}")
    } else {
      switch url.path {
      case "/v2/paths/" + Fixture.first:
        (status, body) = (200, """
          {"path_id":"\(Fixture.first)","title":"Second alphabetically","publication_id":"fixture-a","steps":[]}
          """)
      case "/v2/paths/" + Fixture.second:
        (status, body) = (200, """
          {"path_id":"\(Fixture.second)","title":"First alphabetically","publication_id":"\(Fixture.publication)",
           "steps":[{"step_id":"\(Fixture.step)","mode":"practice","title":"Greeting a patient",
                     "patient_name":"Sample Patient","portrait_key":"neutral","task":"Say hello","estimated_minutes":2}]}
          """)
      case "/v2/paths/" + Fixture.second + "/progress":
        precondition(url.query == "publication_id=" + Fixture.publication)
        (status, body) = (200, """
          {"path_id":"\(Fixture.second)","publication_id":"\(Fixture.publication)",
           "steps":[{"step_id":"\(Fixture.step)","completed":true,"can_start":true}]}
          """)
      case "/v2/paths/" + Fixture.unpublished:
        (status, body) = (404, "{}")
      default:
        preconditionFailure("Unexpected course request: \(url.path)")
      }
    }
    let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: nil, headerFields: nil)!
    client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
    client?.urlProtocol(self, didLoad: Data(body.utf8))
    client?.urlProtocolDidFinishLoading(self)
  }
}

@main private struct VerifyCourseAccess {
  static func main() async throws {
    let access = try LearnerAccess(token: Fixture.token)
    precondition(access.courseIDs == [Fixture.first, Fixture.second, Fixture.unpublished])
    precondition(access.pathID == Fixture.first)
    precondition(access.selectingCourse(Fixture.ungranted) == nil)
    let single = try LearnerAccess(token: Fixture.credential([Fixture.second]))
    precondition(single.pathID == Fixture.second)

    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [CourseProtocol.self]
    let api = API(session: URLSession(configuration: config), access: access)
    let choices = try await api.publishedCourseChoices()
    precondition(choices.map(\.id) == [Fixture.second, Fixture.first])

    let selected = access.selectingCourse(Fixture.second)!
    let reloaded = try JSONDecoder().decode(LearnerAccess.self, from: JSONEncoder().encode(selected))
    precondition(reloaded.pathID == Fixture.second && reloaded.courseIDs == access.courseIDs)
    let secondCourse = api.withAccess(reloaded)
    precondition(secondCourse.storageScope != api.storageScope)
    precondition(api.storageScope(for: Fixture.second) == secondCourse.storageScope)
    let course = try await secondCourse.publishedCourse()
    precondition(course?.versionId == Fixture.publication)
    precondition(course?.steps.first?.status == "completed")

    do {
      _ = try await api.withAccess(single).publishedCourseChoices()
      preconditionFailure("An unauthenticated response must not be presented as an empty catalogue.")
    } catch let error as ClientError {
      precondition(error.status == 401)
    }
    print("Learner course access checks passed.")
  }
}
