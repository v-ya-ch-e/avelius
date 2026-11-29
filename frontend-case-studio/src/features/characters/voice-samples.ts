import type { Character } from "@/lib/contracts"

// These public provider samples follow VOICE_CATALOGUE in backend/contracts/avelius_contracts/v2.py.
const providerVoices: Record<Character["voice_key"], string> = {
  maya: "coral",
  lina: "sage",
  alex: "ash",
}

export function playVoiceSample(
  voice: Character["voice_key"],
  onStatus: (status: "playing" | "ended" | "error") => void,
) {
  const audio = new Audio(`https://cdn.openai.com/API/docs/audio/${providerVoices[voice]}.wav`)
  let stopped = false

  function stop() {
    if (stopped) return
    stopped = true
    audio.onended = null
    audio.onerror = null
    audio.pause()
    audio.removeAttribute("src")
    audio.load()
  }

  function finish(status: "ended" | "error") {
    if (stopped) return
    stop()
    onStatus(status)
  }

  audio.onended = () => finish("ended")
  audio.onerror = () => finish("error")
  void audio.play().then(() => {
    if (!stopped) onStatus("playing")
  }, () => finish("error"))
  return stop
}
