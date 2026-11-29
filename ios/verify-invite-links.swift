import Foundation

@main struct VerifyInviteLinks {
  static func main() {
    let host = CommandLine.arguments.dropFirst().first ?? "doubleu.team"
    let otherHost = host == "doubleu.team" ? "learner.staging.example.test" : "doubleu.team"
    precondition(AveliusService.host == host, "Unexpected service host")
    precondition(AveliusService.validatedHost("Learner.Staging.Example.Test") == "learner.staging.example.test")
    for invalidHost in [
      "", "localhost", "https://doubleu.team", "doubleu.team:443", "doubleu.team/learner",
      "user@doubleu.team", "doubleu.team?mode=test", "doubleu.team#fragment", "*.doubleu.team",
      "doubleu.team.", "doubleu..team", "-app.doubleu.team", "app-.doubleu.team", "app_name.doubleu.team",
      "127.0.0.1", "[::1]", " doubleu.team", "doubleu.team\n", "tést.example",
      String(repeating: "a", count: 64) + ".example",
      Array(repeating: String(repeating: "a", count: 63), count: 4).joined(separator: "."),
    ] {
      precondition(AveliusService.validatedHost(invalidHost) == nil, "Unexpected service hostname accepted")
    }

    let code = "fictional_enrollment_code_example_0001"
    let canonical = "https://\(host)/join#code=" + code
    precondition(LearnerInviteCode(url: URL(string: canonical)!)?.value == code)
    precondition(LearnerInviteCode(input: " \(canonical)\n")?.value == code)
    precondition(LearnerInviteCode(input: "\n\(code) ")?.value == code)
    precondition(LearnerInviteCode.isJoinURL(URL(string: "https://\(host)/join")!))
    for invalid in [
      "http://\(host)/join#code=" + code,
      "https://www.\(host)/join#code=" + code,
      "https://\(otherHost)/join#code=" + code,
      "https://\(host)@other.test/join#code=" + code,
      "https://other.test@\(host)/join#code=" + code,
      "https://\(host):1443/join#code=" + code,
      "https://\(host)/join/",
      "https://\(host)/join?code=" + code,
      "https://\(host)/join",
      "https://\(host)/join#code=" + code + "&code=" + code,
      "https://\(host)/join#code=%66" + code.dropFirst(),
      "https://\(host)/join#code=",
      "invalid-short-code",
      String(repeating: "a", count: 129),
    ] {
      precondition(LearnerInviteCode(input: invalid) == nil, "Unexpected invitation format accepted")
    }
    print("Learner invitation link checks passed.")
  }
}
