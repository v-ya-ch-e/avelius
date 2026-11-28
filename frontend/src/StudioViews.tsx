import { Avatar, Button } from "./ui";
import type { Character, Step, Studio } from "./api";
export function Icon({ name }: { name: string }) {
  return <img className="icon" src={"/" + name + ".svg"} alt="" />;
}
function Chip({ icon, children }: { icon: string; children: React.ReactNode }) {
  return (
    <span className="chip">
      <Icon name={icon} />
      {children}
    </span>
  );
}
export function PathBuilder({
  studio,
  step,
  inspected,
  busy,
  choose,
  add,
  edit,
  move,
}: {
  studio: Studio;
  step: Step | undefined;
  inspected: boolean;
  busy: boolean;
  choose: (id: string) => void;
  add: () => void;
  edit: () => void;
  move: (delta: number) => void;
}) {
  const { steps, characters } = studio.draft;
  const patient = characters.find((c) => c.id === step?.character_id),
    i = step ? steps.indexOf(step) : -1;
  return (
    <div className={"panels " + (!inspected ? "single" : "")}>
      <section className="panel path-list">
        <div className="panel-heading">
          <h2>Path steps</h2>
          <Button disabled={busy || !characters.length} onClick={add}>
            ＋ Add practice step
          </Button>
        </div>
        {steps.map((s, index) => (
          <button
            className={"row " + (s.id === step?.id ? "selected" : "")}
            key={s.id}
            aria-pressed={s.id === step?.id}
            onClick={() => choose(s.id)}
          >
            <b className={"number " + s.kind}>
              {s.kind === "exam" ? "E" : index + 1}
            </b>
            <span className="row-title">
              {s.title}
              <small>
                <Icon name="character" />
                {characters.find((c) => c.id === s.character_id)?.name}
              </small>
            </span>
            <span className={"pill " + s.kind}>
              <Icon name={s.kind === "exam" ? "publish" : "student"} />
              {s.kind === "exam" ? "Exam" : "Practice"}
            </span>
            <span aria-hidden="true">›</span>
          </button>
        ))}
        {!steps.length && <p>No steps have been authored yet.</p>}
      </section>
      {inspected && step && (
        <section className="panel inspector">
          <p>Step details</p>
          <span className={"chip kind " + step.kind}>
            {step.kind === "exam" ? "Exam" : "Practice"}
          </span>
          <h2>{step.title}</h2>
          <div className="chips">
            <Chip icon="topic">{step.topic}</Chip>
            <Chip icon="character">{patient?.name}</Chip>
            <Chip icon="bulb">{step.difficulty}</Chip>
          </div>
          <div className="objective-box">
            <small>
              <Icon name="path" />
              {step.kind === "exam"
                ? "Exam grading criteria"
                : "Practice objectives"}
            </small>
            <p>{step.objectives.join("\n")}</p>
          </div>
          <div className="actions">
            <Button tone="primary" onClick={edit}>
              <Icon name="edit" />
              Edit step
            </Button>
            <Button
              disabled={busy || i === 0 || step.kind === "exam"}
              onClick={() => move(-1)}
            >
              ⌃&nbsp; Move earlier
            </Button>
            <Button
              disabled={busy || steps[i + 1]?.kind !== "practice"}
              onClick={() => move(1)}
            >
              ⌄&nbsp; Move later
            </Button>
          </div>
          <small>The exam stays last.</small>
        </section>
      )}
    </div>
  );
}
export function Characters({
  studio,
  edit,
}: {
  studio: Studio;
  edit: (c: Character) => void;
}) {
  return (
    <section className="character-grid">
      {studio.draft.characters.map((c) => (
        <article key={c.id} className="panel character">
          <div className="character-heading">
            <Avatar name={c.name} portrait={c.portrait_key} />
            <h2>{c.name}</h2>
            <Button aria-label={"Edit " + c.name} onClick={() => edit(c)}>
              <Icon name="edit" />
            </Button>
          </div>
          <div className="chips">
            <Chip icon="mic">
              {studio.voices.find((v) => v.key === c.voice_key)?.label ??
                c.voice_key}
            </Chip>
            <Chip icon="comment">{c.attitude}</Chip>
            <Chip icon="bulb">{c.difficulty}</Chip>
          </div>
        </article>
      ))}
    </section>
  );
}
