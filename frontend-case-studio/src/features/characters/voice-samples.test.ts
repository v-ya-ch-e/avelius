import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { playVoiceSample } from "./voice-samples"

class TestAudio {
  static instance: TestAudio
  readonly playback = Promise.withResolvers<void>()
  onended: (() => void) | null = null
  onerror: (() => void) | null = null
  play = vi.fn(() => this.playback.promise)
  pause = vi.fn()
  removeAttribute = vi.fn()
  load = vi.fn()

  constructor(readonly src: string) {
    TestAudio.instance = this
  }
}

describe("voice samples", () => {
  beforeEach(() => vi.stubGlobal("Audio", TestAudio))
  afterEach(() => vi.unstubAllGlobals())

  it("releases a stopped sample and ignores a late playback rejection", async () => {
    const onStatus = vi.fn()
    const stop = playVoiceSample("maya", onStatus)
    const audio = TestAudio.instance

    stop()
    audio.playback.reject(new Error("The load was aborted"))
    await Promise.resolve()

    expect(audio.pause).toHaveBeenCalledOnce()
    expect(audio.removeAttribute).toHaveBeenCalledWith("src")
    expect(audio.load).toHaveBeenCalledOnce()
    expect(onStatus).not.toHaveBeenCalled()
  })

  it("announces playback and completion for the matching provider voice", async () => {
    const onStatus = vi.fn()
    playVoiceSample("lina", onStatus)
    const audio = TestAudio.instance

    audio.playback.resolve()
    await Promise.resolve()
    audio.onended?.()

    expect(audio.src).toBe("https://cdn.openai.com/API/docs/audio/sage.wav")
    expect(onStatus.mock.calls).toEqual([["playing"], ["ended"]])
  })

  it("reports a failed sample once even when both failure paths fire", async () => {
    const onStatus = vi.fn()
    playVoiceSample("alex", onStatus)
    const audio = TestAudio.instance

    audio.onerror?.()
    audio.playback.reject(new Error("Could not play audio"))
    await Promise.resolve()

    expect(onStatus.mock.calls).toEqual([["error"]])
    expect(audio.pause).toHaveBeenCalledOnce()
  })
})
