import type { CaseSource, Character, Step } from "@/lib/contracts"

export function learnerBriefForPreview(step: Step, source?: CaseSource, character?: Character) {
  const isExam = step.mode === "exam"
  const estimatedMinutes = step.estimated_minutes > 0 ? step.estimated_minutes : null
  if (isExam) return {
    isExam, estimatedMinutes,
    title: "Final patient call",
    patient: "Unknown patient",
    portraitKey: undefined,
    brief: "Introduce yourself and let the patient tell you what brought them here.",
    objectives: [],
  }

  return {
    isExam, estimatedMinutes,
    title: step.title.trim() || "Untitled practice step",
    patient: character?.name ?? "Patient not assigned",
    portraitKey: character?.portrait_key,
    brief: [source?.public_situation, step.task].map(text => text?.trim()).filter(Boolean).join("\n\n"),
    objectives: step.objectives.map(objective => objective.public_focus.trim()).filter(Boolean),
  }
}
