import { Button } from "@/components/ui/button"
import { changedAssignments } from "@/features/steps/model"
import { StudioError } from "@/lib/api"
import type { Character, PathDraft } from "@/lib/contracts"

export function characterRevisionsChanged(error: unknown) {
  return error instanceof StudioError && error.status === 409 && error.fields.some(field =>
    /^\/draft\/steps\/\d+\/character_revision$/.test(field.path))
}

export function CharacterRevisionReview({ draft, characters, onAccept }: {
  draft: PathDraft
  characters: Character[]
  onAccept: (draft: PathDraft) => void
}) {
  const changed = changedAssignments(draft, characters)
  if (!changed.length) return null

  function accept() {
    const revisions = new Map(changed.map(({ step, current }) => [step.id, current.revision]))
    onAccept({ ...draft, steps: draft.steps.map(step => {
      const revision = revisions.get(step.id)
      return revision === undefined ? step : { ...step, character_revision: revision }
    }) })
  }

  return <section className="grid justify-items-start gap-2 rounded-lg border bg-secondary p-4" aria-label="Updated character assignments">
    <h3 className="font-medium">Updated character assignments</h3>
    <p className="text-sm">Review the updated characters before saving this draft.</p>
    <ul className="grid gap-2 text-sm wrap-anywhere">
      {changed.map(({ step, current }) => <li key={step.id}>
        <strong>{step.title}</strong> · {current.name} · revision {step.character_revision} → {current.revision}
        <p className="text-muted-foreground capitalize">
          {current.voice_key} · {current.attitude} · {step.difficulty_override
            ? `${step.difficulty_override} (step override)` : `${current.default_difficulty} (character default)`}
        </p>
        <p className="whitespace-pre-wrap">{current.delivery}</p>
      </li>)}
    </ul>
    <Button type="button" size="sm" onClick={accept}>Accept character updates</Button>
  </section>
}
