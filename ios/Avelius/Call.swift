import AVFAudio
import SwiftUI

struct CallView: View {
  @EnvironmentObject var session: Session
  let encounter: Encounter
  @ObservedObject var voice: Voice
  @AppStorage("captions") private var captions = true
  @AppStorage("callNoise") private var noise = false
  @StateObject private var sampleSpeech = SampleSpeech()
  @State private var sampleMuted = false
  @State private var sampleCaptions = true
  @State private var sampleNoise = false
  private var micMuted: Bool { encounter.isPreview ? sampleMuted : voice.muted }
  private var showCaptions: Bool { encounter.isPreview ? sampleCaptions : captions }
  @State private var checkedGoals = Set<Int>()
  @State private var details = false
  @State private var ending = false
  @State private var width: CGFloat = 0
  @Environment(\.layoutDirection) private var direction
  @Environment(\.scenePhase) private var phase
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  var body: some View {
    VStack(spacing: 12) {
      ZStack {
        Text(encounter.heading).font(.headline)
        HStack {
          Spacer()
          IconControl(symbol: "info.circle", label: "Call details") { details = true }
        }
      }
      ScrollView {
        VStack(spacing: 12) {
          Text(encounter.step.callName).font(.largeTitle.bold()).multilineTextAlignment(.center)
            .padding(.top, 18)
          if !encounter.isPreview {
            Text("Simulated patient").foregroundStyle(Theme.secondary)
          }
          PatientOrb(
            output: encounter.isPreview ? sampleSpeech.output : voice.output,
            interrupted: !encounter.isPreview && voice.interrupted
          )
          .padding(.top, 56).padding(.bottom, 68)
          if encounter.isPreview, let scenario = OfflinePreview.scenario(for: encounter.step) {
            let lines = scenario.callTurns(for: encounter)
            let run = encounter.previewRun
            let index = scenario.firstLine(for: encounter) + (run?.offsets.count ?? 1) - 1
            let line = lines[min(index, lines.count - 1)]
            Text(clockText(run?.offsets.last ?? 0)).font(.subheadline.bold()).monospacedDigit()
              .foregroundStyle(Theme.muted)
            if showCaptions {
              caption(
                line.speaker == "patient" ? encounter.step.callName : "Sample learner", line.text
              )
            }
            HStack(spacing: 12) {
              if line.speaker == "patient" {
                IconControl(
                  symbol: sampleSpeech.active ? "stop.fill" : "speaker.wave.2.fill",
                  label: sampleSpeech.active ? "Stop sample voice" : "Play patient line"
                ) {
                  if sampleSpeech.active {
                    sampleSpeech.stop()
                  } else {
                    sampleSpeech.play(line)
                  }
                }
              }
              Button {
                sampleSpeech.stop()
                if index + 1 == lines.count {
                  ending = true
                } else {
                  session.advancePreview(encounter)
                }
              } label: {
                Label(
                  index + 1 == lines.count ? "Finish sample call" : "Next sample line",
                  systemImage: index + 1 == lines.count ? "checkmark" : "arrow.right"
                ).font(
                  .subheadline.weight(.semibold)
                )
                .padding(.horizontal, 16).frame(minHeight: 44).learnerGlass(
                  in: Capsule(), interactive: true)
              }.buttonStyle(.plain)
            }.padding(.top, 8)
            Problem(text: sampleSpeech.issue)
          } else {
            if let start = voice.started {
              TimelineView(.periodic(from: .now, by: 1)) { tick in
                Text(clockText(Int(tick.date.timeIntervalSince(start) * 1000))).monospacedDigit()
                  .font(.subheadline.bold()).foregroundStyle(Theme.muted)
              }
            } else if !voice.interrupted {
              ProgressView("Joining…")
            }
            if voice.interrupted {
              Text("Connection interrupted").font(.headline)
              Problem(text: voice.message)
              Text("Reconnect to continue where you left off.").font(.callout).foregroundStyle(
                Theme.secondary)
            } else {

              if let moment = encounter.moment, voice.started != nil, voice.captions.isEmpty {
                VStack(spacing: 8) {
                  if captions, let line = encounter.replayCue {
                    caption("Last patient line", line)
                  }
                  Text("Your turn · Resume from " + clockText(moment.atMs))
                    .font(.subheadline.weight(.semibold)).foregroundStyle(Theme.mint)
                }
              }
              if captions, let turn = voice.captions.last, !turn.text.isEmpty {
                caption(turn.speaker == "patient" ? encounter.step.callName : "You", turn.text)
              }
              Problem(text: voice.message)
            }
          }
        }.frame(maxWidth: .infinity)
      }
      if voice.interrupted && !encounter.isPreview {
        VStack(spacing: 10) {
          ActionButton(title: "Reconnect") { session.retryConnection(encounter) }.disabled(
            session.busy)
          ActionButton(
            title: "Finish " + (encounter.isReplay ? "replay" : encounter.step.isExam ? "exam" : "practice"), primary: false
          ) {
            session.finish(encounter, interrupted: true)
          }
        }.padding(.bottom, 8)
      } else {
        GlassControlGroup {
          HStack(spacing: 0) {
            control("Microphone", micMuted ? "mic.slash.fill" : "mic.fill", selected: !micMuted) {
              if encounter.isPreview {
                sampleMuted.toggle()
              } else {
                Task { await voice.toggleMute() }
              }
            }
            control(
              "Captions", showCaptions ? "captions.bubble.fill" : "captions.bubble",
              selected: showCaptions
            ) {
              if encounter.isPreview { sampleCaptions.toggle() } else { captions.toggle() }
            }
            control("End call", "phone.down.fill", destructive: true) { ending = true }
          }
        }.padding(.horizontal, 8).padding(.bottom, 36)
      }
    }.padding(.horizontal, Theme.inset).padding(.top, 6)
      .onChange(of: voice.started) { _, _ in voice.setNoise(noise) }.onChange(of: noise) {
        _, value in voice.setNoise(value)
      }
      .animation(
        reduceMotion ? nil : .smooth(duration: 0.22), value: encounter.previewRun?.offsets.count
      )
      .animation(reduceMotion ? nil : .smooth(duration: 0.2), value: showCaptions)
      .animation(reduceMotion ? nil : .smooth(duration: 0.2), value: micMuted)
      .onDisappear { if encounter.isPreview { sampleSpeech.stop() } }
      .onChange(of: phase) { _, state in
        if state != .active && encounter.isPreview { sampleSpeech.stop() }
        if state == .background && !encounter.isPreview {
          session.finish(encounter, interrupted: true)
        }
      }
      .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.interruptionNotification))
    { note in
      if !encounter.isPreview, let raw = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
        raw == AVAudioSession.InterruptionType.began.rawValue
      {
        session.finish(encounter, interrupted: true)
      }
    }
      .contentShape(Rectangle())
      .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { width = $0 }
      .simultaneousGesture(
        DragGesture(minimumDistance: 20).onEnded { drag in
          let rtl = direction == .rightToLeft
          let edge = rtl ? width - drag.startLocation.x : drag.startLocation.x
          let distance = drag.translation.width * (rtl ? -1 : 1)
          if edge <= 24, distance >= 72, distance > 2 * abs(drag.translation.height) {
            ending = true
          }
        })
      .accessibilityAction(.escape) { ending = true }
      .alert("End this call?", isPresented: $ending) {
        Button("Keep talking", role: .cancel) {}
        Button("End call", role: .destructive) {
          if encounter.isPreview { sampleSpeech.stop() }
          session.finish(encounter, interrupted: !encounter.isPreview && voice.interrupted)
        }
      } message: {
        Text(
          encounter.isPreview
            ? "Save the sample turns you reached and open the summary."
            : "Your available conversation will be saved.")
      }
      .sheet(isPresented: $details) {
        FittedSheet {
          HStack {
            Text("Call details").font(Theme.sheetTitle)
            Spacer()
            SheetClose { details = false }
          }.padding(.horizontal, Theme.inset).padding(.top, 20).padding(.bottom, 14)
        } content: {
          VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 10) {
              HStack(spacing: 12) {
                Portrait(step: encounter.step, size: 54, concealIdentity: encounter.step.isExam)
                VStack(alignment: .leading) {
                  Text(encounter.step.callName).font(.headline)
                  Text(encounter.step.patientSubtitle).font(
                    .caption)
                }
              }
              Text(encounter.step.isExam ? "Your agenda" : encounter.step.title).font(.headline)
              Text(encounter.step.callBrief).font(.subheadline).foregroundStyle(Theme.secondary)
            }.panel()
            if !encounter.step.isExam && !encounter.step.objectives.isEmpty {
              practiceChecklist
            }
            Text("Call settings").font(.headline)
            VStack(alignment: .leading, spacing: 12) {
              Toggle(isOn: encounter.isPreview ? $sampleNoise : $noise) {
                Label("Realistic call noise", systemImage: "waveform")
              }
              Text(
                encounter.isPreview
                  ? "The live call can include background noise. Sample voice playback stays clear."
                  : noise
                    ? "Adds background noise and brief changes in clarity, like a real phone line."
                    : "Clear audio. Hear the patient without simulated line interference."
              ).font(.callout).foregroundStyle(Theme.muted)
            }.panel()
          }.padding(.horizontal, Theme.inset).padding(.bottom, 16)
        } footer: {
          EmptyView()
        }
      }
  }
  private var practiceChecklist: some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack {
        Text("Practice tasks").font(.headline)
        Spacer()
        Text("\(checkedGoals.count) of \(encounter.step.objectives.count)")
          .font(.subheadline.monospacedDigit()).foregroundStyle(Theme.secondary)
      }
      Text("Check off each task as you go.")
        .font(.subheadline).foregroundStyle(Theme.secondary)
      VStack(spacing: 0) {
        ForEach(Array(encounter.step.objectives.enumerated()), id: \.offset) { index, goal in
          if index > 0 { Divider() }
          Button {
            if checkedGoals.contains(index) { checkedGoals.remove(index) }
            else { checkedGoals.insert(index) }
          } label: {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
              Image(systemName: checkedGoals.contains(index) ? "checkmark.circle.fill" : "circle")
                .foregroundStyle(checkedGoals.contains(index) ? Theme.mint : Theme.muted)
                .accessibilityHidden(true)
              Text(goal).multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)
            }.padding(.vertical, 8).frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
              .contentShape(Rectangle())
          }.buttonStyle(.plain)
            .accessibilityValue(checkedGoals.contains(index) ? "Checked" : "Unchecked")
        }
      }
    }.panel()
  }
  private func caption(_ speaker: String, _ words: String) -> some View {
    VStack(alignment: .leading, spacing: 8) {
      Text(speaker).font(.caption.weight(.semibold)).foregroundStyle(Theme.mint)
      Text(words).font(.body).contentTransition(.opacity)
    }.panel().accessibilityElement(children: .combine)
  }
  private func control(
    _ title: String, _ icon: String, selected: Bool = false, destructive: Bool = false,
    action: @escaping () -> Void
  ) -> some View {
    Button(action: action) {
      Image(systemName: icon).font(.title2).contentTransition(.symbolEffect(.replace))
        .foregroundStyle(selected ? Theme.bg : Theme.text)
        .frame(width: 64, height: 64)
        .learnerGlass(
          in: Circle(),
          tint: destructive
            ? .red.opacity(0.46) : selected ? Theme.mint.opacity(0.96) : nil,
          interactive: true
        )
        .background(selected ? Theme.mint : .clear, in: Circle())
        .frame(maxWidth: .infinity)
    }.buttonStyle(.plain).accessibilityAddTraits(selected ? .isSelected : []).accessibilityLabel(
      title
    ).accessibilityValue(
      destructive
        ? "" : title == "Microphone" ? (selected ? "Unmuted" : "Muted") : selected ? "On" : "Off")
  }
}

private struct GlassControlGroup<Content: View>: View {
  @ViewBuilder var content: Content
  @ViewBuilder var body: some View {
    if #available(iOS 26, *) { GlassEffectContainer(spacing: 8) { content } } else { content }
  }
}
struct PatientOrb: View {
  let output: PatientOutput
  let interrupted: Bool
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @Environment(\.scenePhase) private var phase
  var body: some View {
    PatientOrbAnimation(
      output: output, reduceMotion: reduceMotion,
      paused: interrupted || phase != .active
    )
    .opacity(interrupted ? 0.55 : 1)
  }
}

struct PatientOrbAnimation: View {
  let output: PatientOutput
  let reduceMotion: Bool
  var paused = false

  var body: some View {
    TimelineView(.animation(minimumInterval: reduceMotion ? 1.0 / 20 : 1.0 / 60, paused: paused)) {
      _ in
      let frame = output.frame()
      let level = paused ? 0 : frame.level
      let still = reduceMotion || paused
      ZStack {
        Circle().fill(Theme.mint.opacity(0.42 * level)).blur(radius: 25)
          .scaleEffect(still ? 1 : frame.scale * 1.06)
        PatientOrbGradient(level: level, angle: still ? 0 : frame.angle)
          .saturation(0.86 + 0.75 * level)
          .contrast(0.94 + 0.31 * level)
          .brightness(0.09 * level)
          .scaleEffect(still ? 1 : frame.scale)
      }
    }.frame(width: 168, height: 168)
      .transaction { $0.animation = nil }
      .accessibilityHidden(true)
  }
}

private struct PatientOrbGradient: View {
  let level, angle: Double
  var body: some View {
    ZStack {
      Artwork(name: "orb").rotationEffect(.degrees(14 * sin(angle)))
      Canvas { context, size in
        let bounds = Path(ellipseIn: CGRect(origin: .zero, size: size))
        func bloom(_ color: Color, x: Double, y: Double, radius: Double) {
          context.fill(
            bounds,
            with: .radialGradient(
              Gradient(colors: [color, color.opacity(0)]),
              center: CGPoint(x: x * size.width, y: y * size.height),
              startRadius: 0, endRadius: size.width * radius))
        }
        bloom(
          Color(red: 0.79 + 0.17 * level, green: 0.96, blue: 0.55 - 0.19 * level).opacity(0.85),
          x: 0.40 + 0.32 * cos(angle), y: 0.34 + 0.22 * sin(angle), radius: 0.58)
        bloom(
          Color(red: 0.49, green: 0.96, blue: 1.0).opacity(0.74),
          x: 0.56 - 0.30 * sin(angle), y: 0.44 + 0.29 * cos(angle), radius: 0.51)
        bloom(
          Color(red: 0.04 + 0.12 * level, green: 0.35 - 0.19 * level, blue: 0.68 + 0.25 * level)
            .opacity(0.72 + 0.23 * level),
          x: 0.53 - 0.33 * cos(angle), y: 0.76 - 0.17 * sin(angle), radius: 0.57)
      }
    }.clipShape(Circle())
  }
}
