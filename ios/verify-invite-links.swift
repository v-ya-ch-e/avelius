import Foundation

@main struct VerifyInviteLinks {
  static func main() {
    let code = "fictional_enrollment_code_example_0001"
    let canonical = "https://doubleu.team/join#code=" + code
    precondition(LearnerInviteCode(url: URL(string: canonical)!)?.value == code)
    precondition(LearnerInviteCode(input: " \(canonical)\n")?.value == code)
    precondition(LearnerInviteCode(input: "\n\(code) ")?.value == code)
    precondition(LearnerInviteCode.isJoinURL(URL(string: "https://doubleu.team/join")!))
    for invalid in [
      "http://doubleu.team/join#code=" + code,
      "https://www.doubleu.team/join#code=" + code,
      "https://doubleu.team@other.test/join#code=" + code,
      "https://other.test@doubleu.team/join#code=" + code,
      "https://doubleu.team:1443/join#code=" + code,
      "https://doubleu.team/join/",
      "https://doubleu.team/join?code=" + code,
      "https://doubleu.team/join",
      "https://doubleu.team/join#code=" + code + "&code=" + code,
      "https://doubleu.team/join#code=%66" + code.dropFirst(),
      "https://doubleu.team/join#code=",
      "invalid-short-code",
      String(repeating: "a", count: 129),
    ] {
      precondition(LearnerInviteCode(input: invalid) == nil, "Unexpected invitation format accepted")
    }
    print("Learner invitation link checks passed.")
  }
}
