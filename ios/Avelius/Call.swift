import AVFAudio
import SwiftUI

struct CallView: View {
  @EnvironmentObject var session: Session
  let encounter: Encounter
  @ObservedObject var voice: Voice
  @AppStorage("captions") private var captions = true
  @AppStorage("callNoise") private var noise = false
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
          Button {
            details = true
          } label: {
            Image(systemName: "info.circle").font(.title3).frame(width: 44, height: 44).background(
              Theme.surface, in: Circle())
          }.accessibilityLabel("Call details")
        }
      }
      ScrollView {
        VStack(spacing: 12) {
          Text(encounter.step.patientName).font(.largeTitle.bold()).multilineTextAlignment(.center)
            .padding(.top, 18)
          Text(encounter.isPreview ? "Sample call · microphone off" : "Simulated patient")
            .foregroundStyle(Theme.secondary)
          Artwork(name: "orb").frame(width: 168, height: 168).clipShape(Circle()).scaleEffect(
            reduceMotion ? 1 : 1 + CGFloat(voice.level) * 0.035
          ).opacity(voice.interrupted ? 0.55 : 1).padding(.top, 32).padding(.bottom, 38)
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
              Text(
                (line.speaker == "patient" ? encounter.step.patientName : "Sample learner") + " · "
                  + line.text
              )
              .font(.callout).foregroundStyle(Theme.secondary)
            }
            Button("Next sample line") { sampleLine += 1 }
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
              Button("Reconnect") { session.retryConnection(encounter) }.disabled(session.busy)
              Button("Finish practice") { session.finish(encounter, interrupted: true) }
            } else {
              if voice.muted { Text("Microphone off").font(.callout) }
              if captions, let turn = voice.captions.last, !turn.text.isEmpty {
                Text(
                  (turn.speaker == "patient" ? encounter.step.patientName : "You") + " · "
                    + turn.text
                ).font(.callout).foregroundStyle(Theme.secondary).multilineTextAlignment(.center)
                  .lineLimit(4)
              }
              Problem(text: voice.message)
            }
          }
        }.frame(maxWidth: .infinity)
      }
      HStack(spacing: 0) {
        control("Microphone", micMuted ? "mic.slash.fill" : "mic.fill", selected: micMuted) {
          if encounter.isPreview { sampleMuted.toggle() } else { Task { await voice.toggleMute() } }
        }
        control("Captions", "captions.bubble", selected: showCaptions) {
          if encounter.isPreview { sampleCaptions.toggle() } else { captions.toggle() }
        }
        control("End call", "phone.down.fill", destructive: true) { ending = true }
      }.padding(.bottom, 36)
    }.padding(.horizontal, Theme.inset).padding(.top, 6)
      .onChange(of: voice.started) { _, _ in voice.setNoise(noise) }.onChange(of: noise) {
        _, value in voice.setNoise(value)
      }
      .onChange(of: phase) { _, state in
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
          session.finish(encounter, interrupted: voice.interrupted)
        }
      } message: {
        Text(
          encounter.isPreview
            ? "Open the example result for this call."
            : "Your available conversation will be saved.")
      }
      .sheet(isPresented: $details) {
        VStack(alignment: .leading, spacing: 18) {
          HStack {
            Text("Call details").font(.title.bold())
            Spacer()
            Button("Done") { details = false }
          }
          HStack {
            Portrait(step: encounter.step, size: 64)
            VStack(alignment: .leading) {
              Text(encounter.step.patientName).font(.headline)
              Text(encounter.step.patientSubtitle).font(
                .caption)
            }
          }
          Text(encounter.step.title).font(.headline)
          Text(encounter.step.brief).foregroundStyle(Theme.secondary)
          Divider()
          Text("Call settings").font(.headline)
          Toggle("Realistic call noise", isOn: encounter.isPreview ? $sampleNoise : $noise)
          Text(
            encounter.isPreview
              ? "Preview this setting. Sample calls use text only."
              : noise
                ? "Adds background noise and brief changes in clarity, like a real phone line."
                : "Clear audio. Hear the patient without simulated line interference."
          ).font(.callout).foregroundStyle(Theme.muted)
        }.padding(Theme.inset).presentationDragIndicator(.visible).presentationDetents([
          .medium, .large,
        ]).presentationBackground(Theme.panel)
      }
  }
  private func control(
    _ title: String, _ icon: String, selected: Bool = false, destructive: Bool = false,
    action: @escaping () -> Void
  ) -> some View {
    Button(action: action) {
      VStack(spacing: 8) {
        Image(systemName: icon).font(.title2).frame(width: 64, height: 64).background(
          destructive
            ? Color(red: 0.35, green: 0.12, blue: 0.19) : selected ? Theme.border : Theme.surface,
          in: Circle())
        Text(title).font(.caption.weight(.semibold))
      }.frame(maxWidth: .infinity)
    }.buttonStyle(.plain).accessibilityValue(destructive ? "" : selected ? "On" : "Off")
  }
}
