import AVFAudio
import SwiftUI

struct CallView: View {
  @EnvironmentObject var session: Session
  let encounter: Encounter
  @ObservedObject var voice: Voice
  @AppStorage("captions") private var captions = true
  @AppStorage("callNoise") private var noise = false
  @StateObject private var sampleSpeech = SampleSpeech()
  @State private var sampleLine = 0
  @State private var sampleMuted = false
  @State private var sampleCaptions = true
  @State private var sampleNoise = false
  private var micMuted: Bool { encounter.isPreview ? sampleMuted : voice.muted }
  private var showCaptions: Bool { encounter.isPreview ? sampleCaptions : captions }
  @State private var details = false
  @State private var ending = false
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
          Text(encounter.step.patientName).font(.largeTitle.bold()).multilineTextAlignment(.center)
            .padding(.top, 18)
          Text(encounter.isPreview ? "Sample call · microphone off" : "Simulated patient")
            .foregroundStyle(Theme.secondary)
          PatientOrb(
            output: encounter.isPreview ? sampleSpeech.output : voice.output,
            interrupted: !encounter.isPreview && voice.interrupted
          )
          .padding(.top, 32).padding(.bottom, 38)
          if encounter.isPreview, let scenario = OfflinePreview.scenario(for: encounter.step) {
            let lines = scenario.turns
            let offset =
              encounter.moment.flatMap { moment in
                lines.firstIndex { $0.id == moment.excerpt.turnId }
              } ?? 0
            let line = lines[(offset + sampleLine) % lines.count]
            Text(clockText(line.startMs)).font(.subheadline.bold()).monospacedDigit()
              .foregroundStyle(Theme.muted)
            if showCaptions {
              caption(
                line.speaker == "patient" ? encounter.step.patientName : "Sample learner", line.text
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
                sampleLine += 1
              } label: {
                Label("Next sample line", systemImage: "arrow.right").font(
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

              if captions, let turn = voice.captions.last, !turn.text.isEmpty {
                caption(turn.speaker == "patient" ? encounter.step.patientName : "You", turn.text)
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
            title: "Finish " + (encounter.step.isExam ? "exam" : "practice"), primary: false
          ) {
            session.finish(encounter, interrupted: true)
          }
        }.padding(.bottom, 8)
      } else {
        GlassControlGroup {
          HStack(spacing: 0) {
            control("Microphone", micMuted ? "mic.slash.fill" : "mic.fill", selected: micMuted) {
              if encounter.isPreview {
                sampleMuted.toggle()
              } else {
                Task { await voice.toggleMute() }
              }
            }
            control("Captions", "captions.bubble", selected: showCaptions) {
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
      .animation(reduceMotion ? nil : .smooth(duration: 0.22), value: sampleLine)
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
      .alert("End this call?", isPresented: $ending) {
        Button("Keep talking", role: .cancel) {}
        Button("End call", role: .destructive) {
          if encounter.isPreview { sampleSpeech.stop() }
          session.finish(encounter, interrupted: voice.interrupted)
        }
      } message: {
        Text(
          encounter.isPreview
            ? "Open the example result for this call."
            : "Your available conversation will be saved.")
      }
      .sheet(isPresented: $details) {
        VStack(alignment: .leading, spacing: 14) {
          HStack {
            Text("Call details").font(.title.bold())
            Spacer()
            SheetClose { details = false }
          }
          ScrollView {
            VStack(alignment: .leading, spacing: 16) {
              VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 12) {
                  Portrait(step: encounter.step, size: 54)
                  VStack(alignment: .leading) {
                    Text(encounter.step.patientName).font(.headline)
                    Text(encounter.step.patientSubtitle).font(
                      .caption)
                  }
                }
                Text(encounter.step.title).font(.headline)
                Text(encounter.step.brief).font(.subheadline).foregroundStyle(Theme.secondary)
              }.panel()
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
            }.frame(maxWidth: .infinity, alignment: .leading)
          }.scrollBounceBehavior(.basedOnSize)
        }.padding(Theme.inset).presentationDetents([.fraction(0.62), .large]).learnerSheet()
      }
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
      VStack(spacing: 8) {
        Image(systemName: icon).font(.title2).contentTransition(.symbolEffect(.replace))
          .frame(width: 64, height: 64)
          .learnerGlass(
            in: Circle(),
            tint: destructive
              ? .red.opacity(0.46) : selected ? Theme.color("primary").opacity(0.55) : nil,
            interactive: true)
        Text(
          title == "Microphone" && selected
            ? "Mic muted" : title == "Captions" && selected ? "Captions on" : title
        ).font(.caption.weight(.semibold))
      }.frame(maxWidth: .infinity)
    }.buttonStyle(.plain).accessibilityValue(
      destructive
        ? "" : title == "Microphone" ? (selected ? "Muted" : "Unmuted") : selected ? "On" : "Off")
  }
}

private struct GlassControlGroup<Content: View>: View {
  @ViewBuilder var content: Content
  @ViewBuilder var body: some View {
    if #available(iOS 26, *) { GlassEffectContainer(spacing: 8) { content } } else { content }
  }
}
struct PatientOrb: View {
  @ObservedObject var output: PatientOutput
  let interrupted: Bool
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @Environment(\.scenePhase) private var phase
  var body: some View {
    let level = interrupted ? 0 : output.level
    let still = reduceMotion || interrupted || phase != .active
    ZStack {
      Circle().fill(Theme.mint.opacity(0.42 * level)).blur(radius: 25)
        .scaleEffect(reduceMotion ? 1 : 1.06 + 0.25 * level)
      PatientOrbGradient(still: still, level: level, travel: output.gradientTravel)
        .saturation(0.86 + 0.75 * level)
        .contrast(0.94 + 0.31 * level)
        .brightness(0.09 * level)
        .scaleEffect(reduceMotion ? 1 : 1 + 0.28 * level)
    }.frame(width: 168, height: 168).opacity(interrupted ? 0.55 : 1)
      .animation(reduceMotion || interrupted ? nil : .linear(duration: 0.016), value: level)
      .accessibilityHidden(true)
  }
}

struct PatientOrbGradient: View {
  let still: Bool
  var level: Double = 0
  var travel: Double = 0
  var body: some View {
    TimelineView(.animation(minimumInterval: 1.0 / 60, paused: still)) { tick in
      let angle =
        still
        ? 0
        : 2 * Double.pi
          * tick.date.timeIntervalSinceReferenceDate
          .truncatingRemainder(dividingBy: 12) / 12 + travel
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
}
