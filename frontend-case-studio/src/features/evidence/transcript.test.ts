import { describe, expect, it } from "vitest"
import type { Transcript } from "@/lib/contracts"
import { transcriptEntries } from "./transcript"

type Turn = Transcript["turns"][number]

function turn(id: string, attributes: Partial<Turn> = {}): Turn {
  return {
    id, speaker: "patient", start_ms: 1000, end_ms: null, text: "Please go on.",
    finality: "final", interrupted: false, delivery: "played", verified_prefix_chars: 13,
    ...attributes,
  }
}

describe("call timeline", () => {
  it("keeps verified Unicode text under the original turn ID and omits unplayed wording", () => {
    const spoken = turn("spoken", {
      text: "I’m 🙂. This was not played.", delivery: "partial", verified_prefix_chars: 6, interrupted: true,
    })
    const unheard = turn("unheard", { delivery: "unverified" })
    const entries = transcriptEntries([spoken, unheard])
    expect(entries[0]).toEqual({ kind: "message", turn: spoken, text: "I’m 🙂." })
    expect(entries[1]).toMatchObject({ kind: "gap", turn: { id: "unheard" } })
  })

  it("combines only consecutive gaps from the same speaker and preserves interruptions", () => {
    const first = turn("one", { delivery: "unverified" })
    const second = turn("two", { start_ms: 2000, delivery: "unverified", interrupted: true })
    const otherSpeaker = turn("three", { speaker: "student", start_ms: 2500, delivery: "unverified" })
    const spoken = turn("four", { start_ms: 3000 })
    const later = turn("five", { start_ms: 4000, verified_prefix_chars: 0 })
    expect(transcriptEntries([first, second, otherSpeaker, spoken, later])).toEqual([
      { kind: "gap", turn: first, last: second, interrupted: true },
      { kind: "gap", turn: otherSpeaker, last: otherSpeaker, interrupted: false },
      { kind: "message", turn: spoken, text: "Please go on." },
      { kind: "gap", turn: later, last: later, interrupted: false },
    ])
  })
})
