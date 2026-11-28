import { useState } from "react";
import {
  difficulties,
  portraitKeys,
  type Character,
  type Step,
  type Studio,
} from "./api";
import { Avatar, Button, ErrorLine, Modal } from "./ui";
import { Icon } from "./StudioViews";
type Actions = { busy: boolean; error: string; close: () => void };
export function StepEditor({
  initial,
  studio,
  save,
  ...actions
}: Actions & { initial: Step; studio: Studio; save: (s: Step) => void }) {
  const [s, set] = useState(initial),
    [text, setText] = useState(initial.objectives.join("\n"));
  const exam = s.kind === "exam";
  return (
    <Modal title={exam ? "Edit exam" : "Edit practice step"} {...actions}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save({
            ...s,
            title: s.title.trim(),
            topic: s.topic.trim(),
            objectives: text
              .split("\n")
              .map((x) => x.trim())
              .filter(Boolean),
          });
        }}
      >
        <fieldset disabled={actions.busy}>
          <label>
            Case title
            <input
              required
              value={s.title}
              onChange={(e) => set({ ...s, title: e.target.value })}
            />
          </label>
          <p className="choice-label" id="topic-label">
            Topic
          </p>
          <div
            className="choice-list"
            role="group"
            aria-labelledby="topic-label"
          >
            {Array.from(
              new Set(
                [
                  ...(exam
                    ? [
                        "Respond to a concern",
                        "Explain next steps",
                        "Follow-up",
                      ]
                    : [
                        "Opening a call",
                        "Daily routines",
                        "Follow-up",
                        "Next steps",
                      ]),
                  s.topic,
                ].filter(Boolean),
              ),
            ).map((v, i) => (
              <button
                type="button"
                key={v}
                aria-pressed={s.topic === v}
                onClick={() => set({ ...s, topic: v })}
              >
                <Icon name={["comment", "clock", "arrow", "topic"][i % 4]} />
                {v}
              </button>
            ))}
          </div>
          <p className="choice-label" id="person-label">
            Assigned character
          </p>
          <div
            className="choice-list portraits"
            role="group"
            aria-labelledby="person-label"
          >
            {studio.draft.characters.map((c) => (
              <button
                type="button"
                key={c.id}
                aria-pressed={s.character_id === c.id}
                onClick={() =>
                  set({ ...s, character_id: c.id, difficulty: c.difficulty })
                }
              >
                <Avatar name={c.name} portrait={c.portrait_key} />
                {c.name.split(" ")[0]}
              </button>
            ))}
          </div>
          <DifficultyField
            value={s.difficulty}
            change={(difficulty) => set({ ...s, difficulty })}
          />
          <label>
            {exam ? "Exam grading criteria" : "Practice objectives"}
            <textarea
              required
              rows={2}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </label>
          <div className="choice-list">
            {(exam
              ? [
                  "Acknowledge concern",
                  "Confirm next steps",
                  "Clarify and summarize",
                ]
              : [
                  "Open and listen",
                  "Clarify and summarize",
                  "Confirm next steps",
                ]
            ).map((v) => (
              <button
                type="button"
                key={v}
                onClick={() =>
                  setText(
                    [
                      ...text
                        .split("\n")
                        .filter(Boolean)
                        .filter((x) => x !== v),
                      v,
                    ].join("\n"),
                  )
                }
              >
                {v}
              </button>
            ))}
          </div>
          {exam && (
            <small>
              Learners see the criteria only after completing the call.
            </small>
          )}
          <ErrorLine message={actions.error} />
          <footer>
            <Button onClick={actions.close}>Cancel</Button>
            <Button
              tone="primary"
              type="submit"
              disabled={
                !text.trim() ||
                !s.title.trim() ||
                !s.topic.trim() ||
                !s.character_id
              }
            >
              {actions.busy ? "Saving…" : exam ? "Save exam" : "Save step"}
            </Button>
          </footer>
        </fieldset>
      </form>
    </Modal>
  );
}
export function CharacterEditor({
  initial,
  studio,
  save,
  ...actions
}: Actions & {
  initial: Character;
  studio: Studio;
  save: (c: Character) => void;
}) {
  const [c, set] = useState(initial);
  return (
    <Modal title="Character settings" {...actions}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save({ ...c, name: c.name.trim() });
        }}
      >
        <fieldset disabled={actions.busy}>
          <label>
            Character name
            <input
              required
              value={c.name}
              onChange={(e) => set({ ...c, name: e.target.value })}
            />
          </label>
          <label>
            Portrait
            <select
              value={c.portrait_key}
              onChange={(e) => set({ ...c, portrait_key: e.target.value })}
            >
              <option value="neutral">Initials</option>
              {portraitKeys.map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </label>
          <label>
            Voice
            <select
              required
              value={c.voice_key}
              onChange={(e) => set({ ...c, voice_key: e.target.value })}
            >
              <option value="" disabled>
                Select voice
              </option>
              {studio.voices.map((v) => (
                <option value={v.key} key={v.key}>
                  {v.label}
                </option>
              ))}
            </select>
          </label>
          <div className="choice-list" role="group" aria-label="Voice options">{(studio.voices.map(v=>[v.key,v.label])).map(([key,label])=><button key={key} type="button" aria-pressed={c.voice_key===key} onClick={()=>set({...c,voice_key:key})}>{label}</button>)}</div>
          <label>
            Attitude
            <select
              value={c.attitude}
              onChange={(e) => set({ ...c, attitude: e.target.value })}
            >
              {Array.from(
                new Set([
                  "Open",
                  "Curious",
                  "Reserved",
                  "Distracted",
                  "Concerned",
                  c.attitude,
                ]),
              ).map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <div className="choice-list" role="group" aria-label="Attitude options">{(['Open','Curious','Reserved','Concerned','Distracted'].map(v=>[v,v])).map(([key,label])=><button key={key} type="button" aria-pressed={c.attitude===key} onClick={()=>set({...c,attitude:key})}>{label}</button>)}</div>
          <DifficultyField
            label="Default difficulty"
            value={c.difficulty}
            change={(difficulty) => set({ ...c, difficulty })}
          />
          <small>Each practice step or exam can override this default.</small>
          <ErrorLine message={actions.error} />
          <footer>
            <Button onClick={actions.close}>Cancel</Button>
            <Button
              tone="primary"
              type="submit"
              disabled={!c.name.trim() || !c.voice_key}
            >
              {actions.busy ? "Saving…" : "Save character"}
            </Button>
          </footer>
        </fieldset>
      </form>
    </Modal>
  );
}
function DifficultyField({
  value,
  change,
  label = "Difficulty",
}: {
  value: Step["difficulty"];
  change: (value: Step["difficulty"]) => void;
  label?: string;
}) {
  return (
    <>
      <p className="choice-label" id="difficulty-label">
        {label}
      </p>
      <div
        className="choice-list"
        role="group"
        aria-labelledby="difficulty-label"
      >
        {difficulties.map((d, i) => (
          <button
            type="button"
            key={d}
            aria-pressed={value === d}
            onClick={() => change(d)}
          >
            <Icon name={["student", "bulb", "alert"][i]} />
            {d}
          </button>
        ))}
      </div>
    </>
  );
}
export function Preview({
  studio,
  selected,
  close,
}: {
  studio: Studio;
  selected?: string;
  close: () => void;
}) {
  const [id, select] = useState(selected ?? studio.draft.steps[0]?.id);
  const step = studio.draft.steps.find((s) => s.id === id),
    person = studio.draft.characters.find((c) => c.id === step?.character_id);
  return (
    <Modal title="Learner preview" wide close={close}>
      <div className="preview-grid">
        <div>
          <p>Learning path</p>
          <div className="phone-preview">
            <div className="phone-status" />
            <img src="/wordmark.svg" alt="Avelios" className="brand" />
            {studio.draft.steps.map((s) => {
              const c = studio.draft.characters.find(
                (c) => c.id === s.character_id,
              );
              return (
                <button
                  key={s.id}
                  aria-pressed={id === s.id}
                  className="preview-stop"
                  onClick={() => select(s.id)}
                >
                  {c && <Avatar name={c.name} portrait={c.portrait_key} />}
                  <span>
                    <small>{s.kind === "exam" ? "Exam" : "Practice"}</small>
                    {s.title}
                    <small>{c?.name}</small>
                  </span>
                </button>
              );
            })}
            <div className="phone-home" />
          </div>
        </div>
        <div>
          <p>Case brief</p>
          <div className="phone-preview">
            <div className="phone-status" />
            <h2>Before the call</h2>
            {step && person && (
              <>
                <div className="phone-card">
                  <small>{step.topic}</small>
                  <h3>{step.title}</h3>
                  <Avatar name={person.name} portrait={person.portrait_key} />
                  <strong>{person.name}</strong>
                  <small>Simulated patient</small>
                </div>
                <div className="phone-card">
                  {step.kind === "practice" ? (
                    <>
                      <strong>Your objectives</strong>
                      <p>{step.objectives.join(" ")}</p>
                    </>
                  ) : (
                    <p>Exam criteria are revealed after the call.</p>
                  )}
                </div>
                <span className="preview-cta">Start conversation</span>
              </>
            )}
            <div className="phone-home" />
          </div>
        </div>
      </div>
    </Modal>
  );
}
