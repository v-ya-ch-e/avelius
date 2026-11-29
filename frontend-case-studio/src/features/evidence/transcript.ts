import type { Transcript } from "@/lib/contracts"

type Turn = Transcript["turns"][number]
type Entry = { kind: "message"; turn: Turn; text: string }
  | { kind: "gap"; turn: Turn; last: Turn; interrupted: boolean }

export function delivered(turn: Turn) {
  if (turn.speaker === "patient" && turn.delivery !== "played" && turn.delivery !== "partial") return ""
  if (turn.speaker === "student" && turn.delivery !== "captured") return ""
  return Array.from(turn.text).slice(0, turn.verified_prefix_chars).join("")
}

export function transcriptEntries(turns: Turn[]): Entry[] {
  const entries: Entry[] = []
  for (const turn of turns) {
    const text = delivered(turn)
    const previous = entries.at(-1)
    if (text.trim()) {
      entries.push({ kind: "message", turn, text })
    } else if (previous?.kind === "gap" && previous.turn.speaker === turn.speaker) {
      previous.last = turn
      previous.interrupted ||= turn.interrupted
    } else {
      entries.push({ kind: "gap", turn, last: turn, interrupted: turn.interrupted })
    }
  }
  return entries
}

export function clock(ms: number) {
  const seconds = Math.floor(ms / 1000)
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0")
}
