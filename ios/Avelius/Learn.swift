import AVFAudio
import SwiftUI

struct LearnView: View {
  @Binding var appearance: LearnerAppearance
  @Binding var selectedBrief: LearningStep?
  @EnvironmentObject var session: Session
  @ScaledMetric(relativeTo: .body) private var rowHeight: CGFloat = 149
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @Environment(\.dynamicTypeSize) private var textSize
  @Environment(\.layoutDirection) private var layoutDirection
  let openAccount: (LearnerAccountPage) -> Void
  let briefDismissed: () -> Void
  @State private var selectedLessonID: String?
  @State private var pagingLesson = false
  private var lessons: [Lesson] { session.course?.lessons ?? [] }
  private var lessonIndex: Int? {
    session.course?.lessonIndex(selecting: selectedLessonID)
  }
  @State private var previewVersion = ""
  @State private var retryingCourse = false
  var body: some View {
    let headerLayout = textSize.isAccessibilitySize
      ? AnyLayout(VStackLayout(alignment: .trailing, spacing: 8))
      : AnyLayout(HStackLayout(spacing: 8))
    VStack(spacing: 0) {
      headerLayout {
        CourseHeader { openAccount(.invite()) }
          .frame(maxWidth: .infinity, alignment: .leading)
        HStack(spacing: 8) {
          LearnerAppearancePicker(appearance: $appearance)
          profileButton
        }
        .fixedSize()
      }.padding(.horizontal, 12).padding(.vertical, 9)
        .background {
          LinearGradient(
            colors: [Theme.bg, Theme.bg.opacity(0.68), .clear], startPoint: .top, endPoint: .bottom)
        }
        .zIndex(1)
      lessonPages
        .id(session.course?.versionId)
        .disabled(session.switchingCourse)
      if let index = lessonIndex {
        let lesson = lessons[index]
        let next = index + 1 < lessons.count ? lessons[index + 1] : nil
        HStack(spacing: 10) {
          IconControl(symbol: "chevron.backward", label: "Previous lesson") {
            if index > 0 { selectLesson(lessons[index - 1]) }
          }.disabled(index == 0)
          VStack(alignment: .leading, spacing: 5) {
            Text("Lesson \(index + 1) of \(lessons.count)")
              .font(.caption).foregroundStyle(Theme.secondary)
            Text(lesson.title).font(.headline)
            Text("\(lesson.completed) of \(lesson.steps.count) steps complete")
              .font(.caption).foregroundStyle(Theme.secondary)
            HStack(spacing: 4) {
              ForEach(lesson.steps) { step in
                Capsule().fill(step.status == "completed" ? Theme.mint : Theme.border).frame(height: 4)
              }
            }.accessibilityHidden(true)
          }.frame(maxWidth: .infinity, alignment: .leading).accessibilityElement(children: .combine)
          IconControl(symbol: "chevron.forward", label: next.map { "Next lesson, " + $0.title } ?? "Last lesson") {
            if let next { selectLesson(next) }
          }.disabled(next == nil)
        }.padding(.horizontal, 16).padding(.vertical, 12)
          .learnerGlass(in: RoundedRectangle(cornerRadius: Theme.radius), tint: Theme.panel)
          .padding(.horizontal, Theme.inset).padding(.vertical, 6)
          .background {
            LinearGradient(
              colors: [.clear, Theme.bg.opacity(0.92), Theme.bg], startPoint: .top,
              endPoint: .bottom)
          }
          .accessibilityElement(children: .contain).accessibilityIdentifier("path-progress")
          .disabled(session.switchingCourse)
          .transaction(value: selectedLessonID) { $0.animation = nil }
      }
    }.clipped()
      .animation(reduceMotion ? nil : .smooth(duration: 0.28), value: session.course)
      .onChange(of: session.course?.versionId) { _, _ in selectedLessonID = nil }
      .onChange(of: session.showingPreview) { wasPreview, nowPreview in
        if wasPreview, !nowPreview, let selectedBrief {
          self.selectedBrief = session.publishedMatch(for: selectedBrief)
        }
      }
      .sheet(item: $selectedBrief, onDismiss: briefDismissed) { initial in
        if let step = session.course?.steps.first(where: { $0.id == initial.id })
          ?? (!session.showingPreview && previewVersion == OfflinePreview.versionId
            ? session.publishedMatch(for: initial) : nil)
        {
          CaseBriefSheet(
            step: step, sample: session.showingPreview,
            updated: previewVersion != session.course?.versionId, close: { selectedBrief = nil },
            lastAttempt: {
              selectedBrief = nil
              session.openLastAttempt(step)
            },
            start: {
              if previewVersion != session.course?.versionId {
                previewVersion = session.course?.versionId ?? ""
                return
              }
              selectedBrief = nil
              if session.showingPreview
                || (UserDefaults.standard.bool(forKey: "transcriptionAcknowledged")
                  && AVAudioApplication.shared.recordPermission == .granted)
              {
                session.start(step, expectedVersion: previewVersion)
              } else {
                session.brief(step)
              }
            })
        } else {
          Text("This step changed.").onAppear { selectedBrief = nil }
        }
      }
  }

  @ViewBuilder private var lessonPages: some View {
    if let course = session.course, let index = lessonIndex {
      GeometryReader { viewport in
        let nearby = max(index - 1, 0)..<min(index + 2, lessons.count)
        let direction: CGFloat = layoutDirection == .rightToLeft ? -1 : 1
        ZStack {
          // Keep both pages mounted so they can slide together in either direction.
          ForEach(Array(lessons.enumerated())[nearby], id: \.element.id) { position, lesson in
            let selected = position == index
            lessonScroll(lesson, version: course.versionId, selected: selected)
              .frame(width: viewport.size.width, height: viewport.size.height)
              .offset(x: CGFloat(position - index) * viewport.size.width * direction)
              .allowsHitTesting(selected && !pagingLesson)
              .accessibilityHidden(!selected)
              .transition(.identity)
          }
        }
      }
    } else {
      lessonScroll(nil, version: nil, selected: true)
    }
  }

  private func selectLesson(_ lesson: Lesson) {
    guard !pagingLesson else { return }
    if reduceMotion {
      selectedLessonID = lesson.id
      return
    }
    pagingLesson = true
    withAnimation(.easeInOut(duration: 0.32)) {
      selectedLessonID = lesson.id
    } completion: {
      pagingLesson = false
    }
  }

  private func lessonScroll(_ lesson: Lesson?, version: String?, selected: Bool) -> some View {
    ScrollViewReader { scroll in
      ScrollView {
        VStack(alignment: .leading, spacing: 0) {
          Problem(text: session.courseError)
          if !session.courseError.isEmpty && session.course == nil {
            Button(retryingCourse ? "Retrying…" : "Try again") {
              retryingCourse = true
              Task {
                defer { retryingCourse = false }
                if session.accountState == .legacy {
                  do { try await session.refresh() }
                  catch { session.courseError = error.localizedDescription }
                } else {
                  await session.restoreLearner()
                }
              }
            }.buttonStyle(CompactGlassButton()).disabled(retryingCourse)
              .padding(.vertical, 8)
          }
          Problem(text: session.notice)
          if let lesson, let version {
            lessonContent(lesson, version: version)
          } else if session.courseError.isEmpty && session.notice.isEmpty {
            emptyCourse
          }
        }.padding(.horizontal, Theme.inset).padding(.top, 8).padding(.bottom, Theme.inset)
          .id("lesson-top")
      }.scrollClipDisabled()
        .onChange(of: selected) { _, active in
          guard active else { return }
          var transaction = Transaction(animation: nil)
          transaction.disablesAnimations = true
          withTransaction(transaction) { scroll.scrollTo("lesson-top", anchor: .top) }
        }
    }
  }

  @ViewBuilder private func lessonContent(_ lesson: Lesson, version: String) -> some View {
    if let description = lesson.description, !description.isEmpty {
      VStack(alignment: .leading, spacing: 6) {
        Text("Lesson overview").font(.headline).accessibilityAddTraits(.isHeader)
        Text(description).font(.subheadline).foregroundStyle(Theme.secondary)
          .fixedSize(horizontal: false, vertical: true)
      }
      .frame(maxWidth: .infinity, alignment: .leading)
      .padding(14)
      .background(Theme.panel, in: RoundedRectangle(cornerRadius: Theme.radius))
      .padding(.bottom, 8)
    }
    ForEach(Array(lesson.steps.enumerated()), id: \.element.id) { index, step in
      PathRow(step: step, left: index.isMultiple(of: 2), last: index == lesson.steps.count - 1,
              height: rowHeight) {
        if step.briefPresentation == "sheet"
          || (step.briefPresentation == nil && step.status != "current" && !step.isExam)
        {
          previewVersion = version
          selectedBrief = step
        } else {
          session.brief(step)
        }
      }
    }
  }

  private var profileButton: some View {
    Button {
      openAccount(.profile)
    } label: {
      Group {
        if session.showingPreview {
          Text("MS").font(.system(size: 17, weight: .semibold))
        } else {
          Image(systemName: "person.fill")
        }
      }
      .frame(width: 44, height: 44)
      .learnerGlass(in: Circle(), tint: Theme.border, interactive: true)
    }
    .buttonStyle(.plain)
    .accessibilityLabel("Learner account")
    .disabled(session.switchingCourse || session.busy)
  }

  @ViewBuilder private var emptyCourse: some View {
    if session.course == nil && session.loaded && session.selectedCourseID != nil {
      ContentUnavailableView(
        "Waiting for publication", systemImage: "books.vertical",
        description: Text("Practice will appear here when your educator publishes the course."))
    } else if session.course != nil {
      Text("This course has no practice steps yet.").padding(.vertical, 50)
        .foregroundStyle(Theme.secondary)
    } else if session.courseCatalogLoaded {
      ContentUnavailableView {
        Label("No courses yet", systemImage: "books.vertical")
      } description: {
        Text("Open the course menu to use an invitation from your educator.")
      }
    } else {
      ProgressView("Loading courses").padding(.vertical, 50)
    }
  }
}

private struct CourseHeader: View {
  @EnvironmentObject private var session: Session
  @State private var showingCourses = false
  @State private var joinAfterDismissal = false
  let joinCourse: () -> Void
  private var title: String { session.course?.title ?? session.selectedCourseTitle ?? "Courses" }

  var body: some View {
    Button { showingCourses.toggle() } label: {
      HStack(spacing: 10) {
        titleLabel
        if session.switchingCourse {
          ProgressView().controlSize(.small).accessibilityHidden(true)
        } else {
          Image(systemName: "chevron.down").font(.caption.bold()).foregroundStyle(Theme.mint)
            .accessibilityHidden(true)
        }
      }
      .padding(.horizontal, 14).padding(.vertical, 6).frame(minHeight: 44)
      .contentShape(Capsule())
      .learnerGlass(in: Capsule(), tint: Theme.panel.opacity(0.55), interactive: true)
    }
    .buttonStyle(.plain)
    .accessibilityLabel(title)
    .accessibilityValue(session.showingPreview ? "Offline sample" : "")
    .accessibilityHint("Opens the course menu.")
    .accessibilityAddTraits(.isHeader)
    .popover(isPresented: $showingCourses) {
      CourseList(
        close: { showingCourses = false },
        joinCourse: {
          joinAfterDismissal = true
          showingCourses = false
        })
        .presentationCompactAdaptation(.popover)
        .presentationBackground(Theme.panel)
        .onDisappear {
          guard joinAfterDismissal else { return }
          joinAfterDismissal = false
          joinCourse()
        }
    }
  }

  private var titleLabel: some View {
    HStack(spacing: 8) {
      Artwork(name: "mark", templated: true)
        .foregroundStyle(Theme.wordmark)
        .frame(width: 26, height: 18)
      VStack(alignment: .leading, spacing: 2) {
        Text(title).font(.headline).lineLimit(2)
        if session.showingPreview {
          Text("Offline sample").font(.caption).foregroundStyle(Theme.secondary)
        }
      }
    }
  }
}

private struct CourseList: View {
  @EnvironmentObject private var session: Session
  @State private var choices: [CourseChoice]?
  @State private var loadIssue = ""
  @State private var selectionIssue = ""
  @State private var reload = 0
  let close, joinCourse: () -> Void

  var body: some View {
    VStack(alignment: .leading, spacing: 8) {
      if !session.showingPreview {
        Text("Your courses").font(.subheadline.weight(.semibold)).foregroundStyle(Theme.secondary)
          .accessibilityAddTraits(.isHeader)
          .padding(.horizontal, 10)
        availableCourses
        Divider()
      }
      Button(action: joinCourse) {
        HStack(spacing: 10) {
          Image(systemName: "plus").foregroundStyle(Theme.mint).accessibilityHidden(true)
          Text("Join a course").font(.subheadline.weight(.medium))
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.horizontal, 10).padding(.vertical, 8).frame(minHeight: 44)
        .contentShape(RoundedRectangle(cornerRadius: 12))
      }
      .buttonStyle(PathPress())
      .disabled(session.switchingCourse)
    }
    .padding(10).frame(idealWidth: 300, maxWidth: 340, alignment: .leading)
    .foregroundStyle(Theme.text)
    .task(id: reload) {
      guard !session.showingPreview else { return }
      do {
        let result = try await session.loadCourseChoices()
        try Task.checkCancellation()
        choices = result
      } catch {
        if !Task.isCancelled { loadIssue = coursePickerError(error) }
      }
    }
  }

  @ViewBuilder private var availableCourses: some View {
    if let choices {
      if choices.isEmpty {
        Text("No available courses yet.").font(.subheadline)
          .fixedSize(horizontal: false, vertical: true).padding(10)
      } else {
        ViewThatFits(in: .vertical) {
          courseRows(choices).fixedSize(horizontal: false, vertical: true)
          ScrollView { courseRows(choices) }
        }.frame(maxHeight: 280)
      }
      if session.switchingCourse {
        ProgressView("Opening course").padding(.horizontal, 10).padding(.vertical, 4)
      } else if !selectionIssue.isEmpty {
        Problem(text: selectionIssue).padding(.horizontal, 10)
      }
    } else if loadIssue.isEmpty {
      ProgressView("Loading courses").padding(10)
    } else {
      Problem(text: loadIssue).padding(.horizontal, 10)
      Button("Try again") {
        loadIssue = ""
        reload += 1
      }.buttonStyle(CompactGlassButton())
    }
  }

  private func courseRows(_ choices: [CourseChoice]) -> some View {
    VStack(spacing: 4) {
      ForEach(choices) { choice in
        let selected = choice.id == session.selectedCourseID
        Button {
          if selected {
            close()
            return
          }
          selectionIssue = ""
          Task {
            do {
              try await session.selectCourse(choice.id)
              close()
            } catch { selectionIssue = coursePickerError(error) }
          }
        } label: {
          HStack(spacing: 10) {
            Image(systemName: "book.closed").foregroundStyle(selected ? Theme.mint : Theme.secondary)
              .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
              Text(choice.title).font(.subheadline.weight(selected ? .semibold : .medium))
              if choice.publicationId == nil {
                Text("Waiting for publication").font(.caption).foregroundStyle(Theme.secondary)
              }
            }
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            if selected {
              Image(systemName: "checkmark").font(.caption.bold()).foregroundStyle(Theme.mint)
                .accessibilityHidden(true)
            }
          }
          .padding(.horizontal, 10).padding(.vertical, 8).frame(minHeight: 44)
          .background(selected ? Theme.mint.opacity(0.12) : .clear, in: RoundedRectangle(cornerRadius: 12))
          .contentShape(RoundedRectangle(cornerRadius: 12))
        }
        .buttonStyle(PathPress())
        .accessibilityAddTraits(selected ? .isSelected : [])
      }
    }.disabled(session.switchingCourse)
  }

  private func coursePickerError(_ error: Error) -> String {
    if let error = error as? ClientError, [401, 403].contains(error.status) {
      return "Sign in again to open your courses."
    }
    return error.localizedDescription
  }
}

/// Keep the action visible while a long brief or enlarged text scrolls.
struct CaseBriefSheet: View {
  let step: LearningStep
  let sample, updated: Bool
  let close, lastAttempt, start: () -> Void
  var body: some View {
    FittedSheet {
      HStack {
        Text("Case brief").font(Theme.sheetTitle)
        Spacer()
        SheetClose(action: close)
      }.padding(.horizontal, 16).padding(.top, 16).padding(.bottom, 6)
    } content: {
      VStack(alignment: .leading, spacing: 20) {
        VStack(alignment: .leading, spacing: 14) {
          HStack(spacing: 14) {
            Portrait(step: step, size: 72, concealIdentity: step.isExam)
            VStack(alignment: .leading, spacing: 5) {
              Text(step.callName).font(.title3.bold())
              Text(step.patientSubtitle).font(.subheadline).foregroundStyle(Theme.secondary)
            }
          }
          Text(step.callTitle).padding(.top, 8).font(.title2.bold()).fixedSize(
            horizontal: false, vertical: true)
          Text(step.callBrief).foregroundStyle(Theme.secondary)
          Label("\(step.estimatedMinutes) min", systemImage: "clock")
            .font(.caption.weight(.semibold)).padding(.vertical, 5).padding(.horizontal, 9)
            .background(Theme.surface, in: RoundedRectangle(cornerRadius: 8))
        }.panel(fill: Theme.bg)
        if !step.isExam && !step.objectives.isEmpty { BriefGoals(goals: step.objectives) }
        if step.latestAttemptId != nil {
          ActionButton(title: "View last summary", icon: "doc.text", primary: false, action: lastAttempt)
        }
        if updated {
          Text("This brief has been updated. Review the changes before starting.").font(.callout)
            .foregroundStyle(Theme.mint)
        }
      }.padding(.horizontal, 16).padding(.vertical, 12).frame(
        maxWidth: .infinity, alignment: .leading)
    } footer: {
      ActionButton(
        title: updated
          ? "Use updated brief"
          : !step.canStart ? "Locked" : sample ? "Preview call" : "Start case",
        icon: updated ? "arrow.clockwise" : "phone.fill", action: start
      )
      .disabled(!step.canStart && !updated).padding(.horizontal, 16).padding(.vertical, 10)
    }
  }
}
private struct BriefGoals: View {
  let goals: [String]
  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      Text("Practice goals").font(.headline)
      ForEach(Array(goals.enumerated()), id: \.offset) { _, goal in
        HStack(alignment: .firstTextBaseline, spacing: 10) {
          Image(systemName: "circle").foregroundStyle(Theme.muted).accessibilityHidden(
            true)
          Text(goal).fixedSize(horizontal: false, vertical: true)
        }
      }
    }.frame(maxWidth: .infinity, alignment: .leading)
  }
}
private struct PathRow: View {
  @Environment(\.colorScheme) private var colorScheme
  let step: LearningStep, left: Bool, last: Bool, height: CGFloat, open: () -> Void
  var completed: Bool { step.status == "completed" }
  var highlighted: Bool { step.canStart && (step.status == "current" || completed) }
  var body: some View {
    Button(action: open) {
      HStack(spacing: 15) {
        if left { avatar }
        VStack(alignment: .leading, spacing: 5) {
          statusLabel
          Text(step.callTitle).font(.headline)
            .foregroundStyle(step.canStart || colorScheme == .dark ? Theme.text : Theme.secondary)
            .fixedSize(horizontal: false, vertical: true)
          Text(step.callName + " · " + String(step.estimatedMinutes) + " min").font(.subheadline)
            .foregroundStyle(Theme.secondary)
        }.frame(maxWidth: .infinity, alignment: .leading)
        if !left { avatar }
      }
        .padding(.leading, left ? 7 : step.isExam ? 16 : 0)
        .padding(.trailing, left ? (step.isExam ? 16 : 0) : 13)
        .padding(.vertical, step.isExam ? 20 : 0)
        .frame(minHeight: height)
        .background {
          if step.isExam {
            let shape = RoundedRectangle(cornerRadius: Theme.radius)
            shape.fill(Theme.panel)
              .overlay { shape.fill(Theme.exam.opacity(step.canStart ? 0.12 : 0.06)) }
              .overlay { shape.strokeBorder(Theme.exam.opacity(step.canStart ? 0.55 : 0.34)) }
              .padding(.vertical, 8)
          }
        }
        .contentShape(Rectangle())
    }.buttonStyle(PathPress())
      .opacity(step.isExam || step.canStart || colorScheme == .light ? 1 : Theme.disabledOpacity)
      .background {
        if !last {
          GeometryReader { g in
            let width = g.size.width
            let h = g.size.height
            let from = left ? CGFloat(51) : width - 57
            let to = left ? width - 57 : CGFloat(51)
            Path { p in
              p.move(to: CGPoint(x: from, y: h / 2))
              p.addCurve(
                to: CGPoint(x: to, y: h * 1.5), control1: CGPoint(x: from, y: h),
                control2: CGPoint(x: to, y: h))
            }.stroke(completed ? Theme.mint.opacity(0.5) : Theme.border, lineWidth: 4)
          }.allowsHitTesting(false)
        }
      }
      .disabled(!step.canStart && step.latestAttemptId == nil)
      .accessibilityElement(children: .combine)
      .accessibilityHint(step.canStart ? "" : "Pass the preceding steps to unlock.")
  }

  @ViewBuilder private var statusLabel: some View {
    if step.isExam {
      Label(
        !step.canStart ? "Locked exam" : completed ? "Exam completed" : "Exam",
        systemImage: "graduationcap.fill"
      )
      .font(.caption.weight(.semibold))
      .foregroundStyle(Theme.exam)
      .fixedSize(horizontal: false, vertical: true)
      .padding(.horizontal, 9).padding(.vertical, 5)
      .background(Theme.exam.opacity(0.12), in: Capsule())
    } else {
      Text(!step.canStart ? "Locked" : completed ? "Completed" : step.status == "current" ? "Up next" : "Upcoming")
        .font(.subheadline.weight(.semibold))
        .foregroundStyle(highlighted ? Theme.mint : Theme.muted)
    }
  }

  private var avatarRing: Color {
    if step.isExam { return Theme.exam.opacity(step.canStart ? 0.85 : 0.5) }
    return completed ? Theme.mint.opacity(0.53) : highlighted ? Theme.mint : Theme.border
  }

  var avatar: some View {
    Portrait(step: step, size: 80, concealIdentity: step.isExam)
      .opacity(!step.canStart && (step.isExam || colorScheme == .light) ? 0.6 : 1)
      .padding(4).background(Theme.bg, in: Circle())
      .overlay {
        Circle().stroke(avatarRing, lineWidth: step.status == "current" ? 3 : 1.5)
      }
      .overlay(alignment: .bottomTrailing) {
        if completed || !step.canStart {
          Image(systemName: step.canStart ? "checkmark" : "lock.fill").font(.caption.bold()).frame(width: 24, height: 24)
            .background(step.canStart ? Theme.mint : Theme.border, in: Circle()).foregroundStyle(step.canStart ? Theme.bg : Theme.text)
        }
      }
  }
}
struct BriefView: View {
  @EnvironmentObject var session: Session
  let step: LearningStep
  @State private var permission = false
  @AppStorage("transcriptionAcknowledged") private var acknowledged = false
  var body: some View {
    VStack(spacing: 0) {
      ScrollView {
        VStack(alignment: .leading, spacing: 24) {
          Text("Before the call").font(.largeTitle.bold())
          VStack(alignment: .leading, spacing: 16) {
            if step.isExam {
              Label("Exam", systemImage: "graduationcap")
                .font(.caption.weight(.semibold))
                .foregroundStyle(Theme.secondary)
            }
            Text(step.callTitle).font(.title2.weight(.semibold))
            HStack {
              Portrait(step: step, size: 56, concealIdentity: step.isExam)
              VStack(alignment: .leading, spacing: 4) {
                Text(step.callName).font(.headline)
                Text(step.patientSubtitle).font(.caption)
                  .foregroundStyle(Theme.secondary)
              }
            }
            Text(step.callBrief).foregroundStyle(Theme.secondary)
            Label("About " + String(step.estimatedMinutes) + " min", systemImage: "clock").font(
              .subheadline
            ).foregroundStyle(Theme.muted)
          }.panel().padding(.top, 4)
          if !step.isExam && !step.objectives.isEmpty {
            Text("Your objectives").font(.title2.bold())
            ForEach(Array(step.objectives.enumerated()), id: \.offset) { _, label in
              HStack(alignment: .firstTextBaseline, spacing: 12) {
                Image(systemName: "circle").foregroundStyle(Theme.muted)
                Text(label).foregroundStyle(Theme.secondary)
              }
            }
          }
          if step.latestAttemptId != nil {
            ActionButton(title: "View last summary", icon: "doc.text", primary: false) { session.openLastAttempt(step) }
          }
          Problem(text: session.notice)
          Problem(text: session.courseError)
          if !session.showingPreview && AVAudioApplication.shared.recordPermission == .denied {
            Link(
              "Open microphone settings",
              destination: URL(string: UIApplication.openSettingsURLString)!)
          }
        }.frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, Theme.inset).padding(
          .top, 7
        ).padding(.bottom, 24)
      }
      VStack {
        if session.changedBrief {
          Text("This brief has been updated. Review the changes before starting.").font(.callout)
        }
        ActionButton(
          title: session.changedBrief
            ? "Use updated brief"
            : !step.canStart ? "Locked" : session.showingPreview
              ? "Preview call"
              : session.busy ? "Joining…" : step.canStart ? "Start conversation" : "Upcoming"
        ) {
          if session.changedBrief {
            session.acknowledge()
          } else if session.showingPreview {
            session.start(step, expectedVersion: OfflinePreview.versionId)
          } else if !acknowledged || AVAudioApplication.shared.recordPermission != .granted {
            permission = true
          } else {
            session.start(step)
          }
        }.disabled(session.busy || (!step.canStart && !session.changedBrief))
      }.padding(.horizontal, Theme.inset).padding(.bottom, 8)
    }.sheet(isPresented: $permission) {
      FittedSheet {
        HStack {
          Image(systemName: "mic.fill").foregroundStyle(Theme.mint)
          Text("Enable your microphone").font(Theme.sheetTitle)
          Spacer()
          SheetClose { permission = false }
        }.padding(.horizontal, Theme.inset).padding(.top, 16).padding(.bottom, 8)
      } content: {
        Text(
          "Use your voice to speak with the simulated patient. Your conversation is transcribed for feedback. You can mute at any time."
        ).foregroundStyle(Theme.secondary).padding(.horizontal, Theme.inset)
      } footer: {
        VStack(spacing: 4) {
          ActionButton(title: "Allow microphone") {
            acknowledged = true
            permission = false
            session.start(step)
          }
          Button("Not now") { permission = false }.frame(maxWidth: .infinity).frame(minHeight: 44)
        }.padding(Theme.inset)
      }
    }
  }
}
