import SwiftUI

enum LearnerAccountPage: Hashable {
  case profile
  case invite(LearnerInviteCode? = nil, invalidLink: Bool = false)
  case signIn(LearnerInviteCode? = nil)
  case create(LearnerInviteCode? = nil)

  var inviteCode: LearnerInviteCode? {
    switch self {
    case .profile: nil
    case .invite(let code, _), .signIn(let code), .create(let code): code
    }
  }

  var title: String {
    switch self {
    case .profile: "Learner account"
    case .invite: "Join a course"
    case .signIn: "Sign in"
    case .create: "Create account"
    }
  }
}

struct LearnerWelcome: View {
  @Binding var appearance: LearnerAppearance
  @EnvironmentObject private var session: Session
  let open: (LearnerAccountPage) -> Void
  let trySample: () -> Void

  var body: some View {
    GeometryReader { viewport in
      ScrollView {
        VStack(spacing: 18) {
          Artwork(name: "wordmark", templated: true)
            .foregroundStyle(Theme.wordmark)
            .frame(width: 162, height: 32)
            .accessibilityRepresentation {
              Text("doubleU").accessibilityAddTraits(.isHeader)
            }
          welcomeActions
          LearnerAppearancePicker(appearance: $appearance)
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: 340)
        .padding(Theme.inset)
        .frame(maxWidth: .infinity, minHeight: viewport.size.height)
      }
      .scrollBounceBehavior(.basedOnSize)
    }
    .background(Theme.bg.ignoresSafeArea())
    .toolbar(.hidden, for: .navigationBar)
  }

  @ViewBuilder private var welcomeActions: some View {
    switch session.accountState {
    case .restoring:
      ProgressView("Restoring your account")
    case .restoreFailed(let message):
      Text("Couldn’t restore your account").font(.headline)
      Text(message).foregroundStyle(Theme.secondary)
      ActionButton(title: "Try again") { Task { await session.restoreLearner() } }
    default:
      Text(session.accountState == .expired
        ? "Your session expired. Sign in to open your courses."
        : "Sign in to join your course and practice patient interviews.")
        .foregroundStyle(Theme.secondary)
      ActionButton(title: "Sign in") { open(.signIn()) }
      ActionButton(title: "Create account", primary: false) { open(.create()) }
      if session.accountState == .signedOut {
        Button("Try sample", action: trySample).buttonStyle(CompactGlassButton())
      }
    }
  }
}

struct LearnerAccountSheet: View {
  @Binding var appearance: LearnerAppearance
  @Binding var page: LearnerAccountPage
  let close: () -> Void

  var body: some View {
    FittedSheet {
      HStack {
        Text(page.title).font(.title2.weight(.semibold)).accessibilityAddTraits(.isHeader)
        Spacer()
        Button(action: close) {
          Image(systemName: "xmark").font(.subheadline.weight(.semibold))
            .foregroundStyle(Theme.secondary)
            .frame(width: 36, height: 36).background(Theme.surface, in: Circle())
            .frame(width: 44, height: 44).contentShape(Rectangle())
        }.buttonStyle(PathPress()).accessibilityLabel("Close")
      }.padding(.horizontal, Theme.inset).padding(.top, 16).padding(.bottom, 4)
    } content: {
      content.id(page)
        .padding(.horizontal, Theme.inset).padding(.vertical, 12)
    } footer: {
      EmptyView()
    }
    .foregroundStyle(Theme.text)
    .tint(Theme.mint)
    .accessibilityElement(children: .contain)
    .accessibilityAddTraits(.isModal)
    .accessibilityIdentifier("learner-account-sheet")
    .preferredColorScheme(appearance.colorScheme)
  }

  @ViewBuilder private var content: some View {
    switch page {
    case .profile:
      LearnerProfile(
        open: { page = $0 },
        close: { if page == .profile { close() } })
    case .signIn(let code), .create(let code):
      let current = page
      LearnerAuthForm(
        create: current == .create(code),
        invited: code != nil,
        complete: {
          guard page == current else { return }
          if let code { page = .invite(code) } else { close() }
        },
        alternate: { page = current == .create(code) ? .signIn(code) : .create(code) },
        back: { page = .invite(code) })
    case .invite(let code, let invalidLink):
      let current = page
      LearnerInvitation(
        code: code, invalidLink: invalidLink, open: { page = $0 },
        close: { if page == current { close() } })
    }
  }
}

struct LearnerAppearancePicker: View {
  @Binding var appearance: LearnerAppearance
  @Environment(\.accessibilityReduceMotion) private var reduceMotion

  var body: some View {
    HStack(spacing: 3) {
      option(.dark, symbol: "moon", label: "Dark theme")
      option(.light, symbol: "sun.max", label: "Light theme")
    }
    .background(alignment: appearance == .dark ? .leading : .trailing) {
      Capsule().fill(Theme.surface)
        .overlay { Capsule().strokeBorder(Theme.border) }
        .frame(width: 44, height: 44)
    }
    .padding(3)
    .background(Theme.bg, in: Capsule())
    .overlay { Capsule().strokeBorder(Theme.border).allowsHitTesting(false) }
    .animation(reduceMotion ? nil : .easeInOut(duration: 0.22), value: appearance)
    .accessibilityElement(children: .contain)
    .accessibilityLabel("Appearance")
  }

  private func option(_ value: LearnerAppearance, symbol: String, label: String) -> some View {
    Button { appearance = value } label: {
      Image(systemName: symbol)
        .font(.system(size: 18, weight: .medium))
        .foregroundStyle(appearance == value ? Theme.mint : Theme.secondary)
        .frame(width: 44, height: 44)
        .contentShape(Capsule())
    }
    .buttonStyle(.plain)
    .accessibilityLabel(label)
    .accessibilityAddTraits(appearance == value ? .isSelected : [])
  }
}

private struct LearnerProfile: View {
  @EnvironmentObject private var session: Session
  @State private var issue = ""
  @State private var signingOut = false
  let open: (LearnerAccountPage) -> Void
  let close: () -> Void

  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      switch session.accountState {
      case .signedIn(let account):
        VStack(alignment: .leading, spacing: 4) {
          Text(account.name).font(.headline)
          Text(account.email).font(.subheadline).foregroundStyle(Theme.secondary).textSelection(.enabled)
        }
      case .legacy:
        Text("Team-issued learner access").font(.headline)
      case .restoring:
        ProgressView("Restoring your account")
      case .restoreFailed(let message):
        Problem(text: message)
        Button("Try again") { Task { await session.restoreLearner() } }.buttonStyle(CompactGlassButton())
      case .signedOut, .expired:
        ActionButton(title: "Sign in") { open(.signIn()) }
        ActionButton(title: "Create account", primary: false) { open(.create()) }
      }
      switch session.accountState {
      case .signedIn, .legacy:
        Divider()
        signOutButton
      default:
        EmptyView()
      }
      Problem(text: issue)
    }
    .disabled(signingOut)
  }

  private var signOutButton: some View {
    Button(role: .destructive) {
      signingOut = true
      issue = ""
      Task {
        defer { signingOut = false }
        do {
          try await session.signOutLearner()
          close()
        } catch { issue = error.localizedDescription }
      }
    } label: {
      Label(signingOut ? "Signing out…" : "Sign out", systemImage: "rectangle.portrait.and.arrow.right")
        .font(.subheadline.weight(.medium))
        .foregroundStyle(Theme.text)
        .padding(.horizontal, 10)
        .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
        .contentShape(Rectangle())
    }.buttonStyle(PathPress())
  }
}

private struct AccountPrimaryButton: View {
  @Environment(\.isEnabled) private var enabled
  let title: String
  var working = false
  let action: () -> Void

  var body: some View {
    Button(action: action) {
      HStack(spacing: 8) {
        if working { ProgressView().tint(Theme.mint).accessibilityHidden(true) }
        Text(title).font(.headline).multilineTextAlignment(.center)
      }
      .foregroundStyle(enabled ? Theme.bg : Theme.secondary)
      .padding(.horizontal, 16)
      .padding(.vertical, 4)
      .frame(maxWidth: .infinity, minHeight: 52)
      .background(enabled ? Theme.mint : Theme.surface, in: RoundedRectangle(cornerRadius: Theme.inputRadius))
      .contentShape(RoundedRectangle(cornerRadius: Theme.inputRadius))
    }.buttonStyle(PathPress())
  }
}

private struct AccountTextButton: View {
  @Environment(\.isEnabled) private var enabled
  let title: String
  let action: () -> Void

  var body: some View {
    Button(action: action) {
      Text(title).font(.subheadline.weight(.semibold)).foregroundStyle(Theme.mint)
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity, minHeight: 44)
        .contentShape(Rectangle())
        .opacity(enabled ? 1 : 0.65)
    }.buttonStyle(PathPress())
  }
}

private struct LearnerAuthForm: View {
  private enum Field: Hashable { case name, email, password, visiblePassword }

  @EnvironmentObject private var session: Session
  @Environment(\.scenePhase) private var phase
  @FocusState private var focus: Field?
  @State private var name = ""
  @State private var email = ""
  @State private var password = ""
  @State private var showsPassword = false
  @State private var issue = ""
  @State private var passwordIssue = ""
  @State private var submitting = false
  let create: Bool
  let invited: Bool
  let complete, alternate, back: () -> Void

  var body: some View {
    let requirements = create ? RegistrationPasswordRequirements(password) : nil
    VStack(alignment: .leading, spacing: 14) {
      if create {
        LearnerInput(title: "Name", isFocused: focus == .name, focus: { focus = .name }) {
          TextField("Name", text: $name, prompt: Text(""))
            .textContentType(.name).textInputAutocapitalization(.words).autocorrectionDisabled()
            .focused($focus, equals: .name).submitLabel(.next)
            .accessibilityLabel("Name")
            .onSubmit { focus = .email }
        }
      }
      LearnerInput(title: "Email", isFocused: focus == .email, focus: { focus = .email }) {
        TextField("Email", text: $email, prompt: Text(""))
          .textContentType(.username).keyboardType(.emailAddress)
          .textInputAutocapitalization(.never).autocorrectionDisabled()
          .focused($focus, equals: .email).submitLabel(.next)
          .accessibilityLabel("Email")
          .onSubmit { focus = passwordField }
      }
      VStack(alignment: .leading, spacing: 8) {
        passwordInput
        if let requirements {
          passwordRequirements(requirements)
        }
        if !passwordIssue.isEmpty {
          Label(passwordIssue, systemImage: "exclamationmark.circle")
            .font(.footnote.weight(.medium))
            .foregroundStyle(Theme.danger)
        }
      }
      if !issue.isEmpty { Problem(text: issue) }
      VStack(spacing: 2) {
        AccountPrimaryButton(title: create ? "Create account" : "Sign in", working: submitting, action: submit)
          .disabled(email.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || password.isEmpty
            || (create && name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            || requirements?.isValid == false)
        AccountTextButton(title: create ? "Sign in instead" : "Create an account", action: alternate)
        if invited { AccountTextButton(title: "Back to invitation", action: back) }
      }
    }
    .disabled(submitting)
    .onChange(of: password) { _, _ in passwordIssue = "" }
    .onChange(of: phase) { _, phase in
      if phase != .active && showsPassword {
        focus = nil
        showsPassword = false
      }
    }
    .onDisappear { password = "" }
  }

  private var passwordField: Field { showsPassword ? .visiblePassword : .password }
  private func passwordRequirements(_ requirements: RegistrationPasswordRequirements) -> some View {
    ViewThatFits(in: .horizontal) {
      HStack(spacing: 8) { passwordChecks(requirements) }.fixedSize(horizontal: true, vertical: false)
      VStack(alignment: .leading, spacing: 6) { passwordChecks(requirements) }
    }
  }

  @ViewBuilder private func passwordChecks(_ requirements: RegistrationPasswordRequirements) -> some View {
    requirement("\(RegistrationPasswordRequirements.minimum)+ characters", met: requirements.meetsMinimum)
    requirement("1 letter", met: requirements.hasLetter)
    requirement("1 digit", met: requirements.hasDigit)
  }

  private func requirement(_ title: String, met: Bool) -> some View {
    Label {
      Text(title).fixedSize(horizontal: false, vertical: true)
    } icon: {
      Image(systemName: met ? "checkmark.circle.fill" : "circle")
        .foregroundStyle(met ? Theme.mint : Theme.secondary)
    }
    .font(.footnote.weight(.medium))
    .foregroundStyle(Theme.secondary)
    .padding(.horizontal, 9)
    .padding(.vertical, 6)
    .background(Theme.surface, in: Capsule())
    .accessibilityElement(children: .ignore)
    .accessibilityLabel(title)
    .accessibilityValue(password.isEmpty ? "Waiting for input" : met ? "Met" : "Not met")
  }

  private var passwordInput: some View {
    LearnerInput(title: "Password", isFocused: focus == passwordField, focus: { focus = passwordField }) {
      HStack(spacing: 4) {
        Group {
          if showsPassword {
            TextField("Password", text: $password, prompt: Text(""))
              .focused($focus, equals: .visiblePassword)
          } else {
            SecureField("Password", text: $password, prompt: Text(""))
              .focused($focus, equals: .password)
          }
        }
        .textContentType(create ? .newPassword : .password)
        .textInputAutocapitalization(.never)
        .autocorrectionDisabled()
        .submitLabel(.go)
        .accessibilityLabel("Password")
        .onSubmit(submit)
        Button(action: togglePasswordVisibility) {
          Image(systemName: showsPassword ? "eye.slash" : "eye")
            .font(.body.weight(.medium)).foregroundStyle(Theme.secondary)
            .frame(width: 44, height: 44).contentShape(Rectangle())
        }.buttonStyle(PathPress())
          .accessibilityLabel(showsPassword ? "Hide password" : "Show password")
      }
    }
  }

  private func togglePasswordVisibility() {
    let wasFocused = focus == passwordField
    showsPassword.toggle()
    if wasFocused { focus = passwordField }
  }

  private func submit() {
    let email = email.trimmingCharacters(in: .whitespacesAndNewlines)
    let name = name.trimmingCharacters(in: .whitespacesAndNewlines)
    let password = password
    guard !submitting, !email.isEmpty, !password.isEmpty, !create || !name.isEmpty else { return }
    guard !create || RegistrationPasswordRequirements(password).isValid else {
      focus = passwordField
      return
    }
    submitting = true
    issue = ""
    passwordIssue = ""
    focus = nil
    showsPassword = false
    Task {
      defer { submitting = false }
      do {
        if create {
          try await session.registerLearner(name: name, email: email, password: password)
        } else {
          try await session.signInLearner(email: email, password: password)
        }
        self.password = ""
        complete()
      } catch {
        if create, let error = error as? ClientError, !error.fieldMessages.isEmpty {
          passwordIssue = error.fieldMessages["/password"] ?? ""
          issue = error.fieldMessages["/display_name"] ?? error.fieldMessages["/email"]
            ?? (passwordIssue.isEmpty ? error.localizedDescription : "")
        } else {
          issue = error.localizedDescription
        }
      }
    }
  }
}

private struct LearnerInvitation: View {
  private struct Lookup: Equatable {
    let code: LearnerInviteCode
    let accountID: String?
  }

  private enum Resolution {
    case entry
    case loading(LearnerInviteCode)
    case course(LearnerInviteCode, CourseChoice)
    case failed(LearnerInviteCode)
  }

  @EnvironmentObject private var session: Session
  @FocusState private var editingCode: Bool
  @State private var text = ""
  @State private var resolution: Resolution
  @State private var issue: String
  @State private var joining = false
  @State private var retryable = false
  let open: (LearnerAccountPage) -> Void
  let close: () -> Void

  init(
    code: LearnerInviteCode?, invalidLink: Bool, open: @escaping (LearnerAccountPage) -> Void,
    close: @escaping () -> Void
  ) {
    _resolution = State(initialValue: code.map(Resolution.loading) ?? .entry)
    _issue = State(initialValue: invalidLink ? "This invitation link is incomplete. Paste a current link or code." : "")
    self.open = open
    self.close = close
  }

  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      switch resolution {
      case .entry:
        Text("Use the link or code your educator shared.").foregroundStyle(Theme.secondary)
        LearnerInput(title: "Invitation link or code", isFocused: editingCode, focus: { editingCode = true }) {
          TextField("Invitation link or code", text: $text, prompt: Text(""))
            .textInputAutocapitalization(.never).autocorrectionDisabled()
            .keyboardType(.URL).focused($editingCode).submitLabel(.go).onSubmit { enter(text) }
            .accessibilityLabel("Invitation link or code")
        }
        PasteButton(payloadType: String.self) { values in
          if let value = values.first { enter(value) }
        }.buttonStyle(.borderless).accessibilityLabel("Paste invitation")
        AccountPrimaryButton(title: "Check invitation") { enter(text) }
          .disabled(text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
      case .loading:
        ProgressView("Checking invitation")
      case .failed(let code):
        if retryable {
          AccountPrimaryButton(title: "Try again") { load(code) }
        }
        AccountTextButton(title: "Use another link or code", action: reset)
      case .course(let code, let course):
        Text(course.title).font(.title3.bold()).accessibilityAddTraits(.isHeader)
        if course.publicationId == nil {
          Text("Waiting for publication").font(.headline)
          Text("You can join now. Practice opens when your educator publishes the course.")
            .foregroundStyle(Theme.secondary)
        }
        actions(for: course, code: code)
        AccountTextButton(title: "Use another link or code", action: reset)
      }
      Problem(text: issue)
    }
    .disabled(joining)
    .onChange(of: accountID) { _, _ in
      if case .course(let code, _) = resolution { load(code) }
    }
    .task(id: lookup) {
      guard let lookup else { return }
      let code = lookup.code
      do {
        let course = try await session.resolveInvite(code: code.value)
        try Task.checkCancellation()
        resolution = .course(code, course)
      } catch {
        guard !Task.isCancelled else { return }
        retryable = (error as? ClientError)?.status != 404
        issue = retryable ? error.localizedDescription : "This invitation is unavailable. Ask your educator for a current link."
        resolution = .failed(code)
      }
    }
  }

  private var lookup: Lookup? {
    if case .loading(let code) = resolution { return Lookup(code: code, accountID: accountID) }
    return nil
  }

  private var accountID: String? {
    if case .signedIn(let account) = session.accountState { return account.id }
    return nil
  }

  @ViewBuilder private func actions(for course: CourseChoice, code: LearnerInviteCode) -> some View {
    switch session.accountState {
    case .signedIn:
      AccountPrimaryButton(title: course.enrolled ? "Open course" : "Enroll", working: joining) {
        join(course, code: code)
      }
    case .restoring:
      ProgressView("Restoring your account")
    case .restoreFailed(let message):
      Problem(text: message)
      Button("Try again") { Task { await session.restoreLearner() } }.buttonStyle(CompactGlassButton())
    case .signedOut, .expired, .legacy:
      AccountPrimaryButton(title: "Create account") { open(.create(code)) }
      AccountTextButton(title: "Sign in") { open(.signIn(code)) }
    }
  }

  private func enter(_ input: String) {
    guard let code = LearnerInviteCode(input: input) else {
      issue = "Enter a valid invitation link or code."
      return
    }
    load(code)
  }

  private func load(_ code: LearnerInviteCode) {
    editingCode = false
    text = ""
    issue = ""
    resolution = .loading(code)
  }

  private func reset() {
    issue = ""
    text = ""
    resolution = .entry
  }

  private func join(_ course: CourseChoice, code: LearnerInviteCode) {
    guard !joining else { return }
    joining = true
    issue = ""
    Task {
      defer { joining = false }
      do {
        session.learn()
        if course.enrolled {
          if session.selectedCourseID != course.id { try await session.selectCourse(course.id) }
        } else {
          _ = try await session.enroll(code: code.value)
        }
        close()
      } catch {
        issue = error.localizedDescription
      }
    }
  }
}
