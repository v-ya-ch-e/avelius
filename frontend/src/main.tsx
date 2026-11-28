import { useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/google-sans";
import tokens from "../../design/tokens.json";
import {
  APIError,
  httpsOrigin,
  request,
  sameDraft,
  type Access,
  type Character,
  type Draft,
  type Step,
  type Studio,
} from "./api";
import { Button, ErrorLine, Modal } from "./ui";
import { CharacterEditor, Preview, StepEditor } from "./Editors";
import { Characters, Icon, PathBuilder } from "./StudioViews";
import "./studio.css";

for (const [k, v] of Object.entries(tokens.color))
  document.documentElement.style.setProperty("--" + k, v);
for (const group of ["radius", "space"] as const)
  for (const [k, v] of Object.entries(tokens[group]))
    document.documentElement.style.setProperty(
      "--" + group + "-" + k,
      v + "px",
    );

type Overlay =
  | { type: "step"; value: Step }
  | { type: "character"; value: Character }
  | { type: "publish" | "preview" };
function App() {
  const [access, authorize] = useState<Access | null>(null),
    [studio, update] = useState<Studio | null>(null);
  const [origin, setOrigin] = useState(
      localStorage.getItem("avelius-origin") ||
        (location.protocol === "https:" ? location.origin : ""),
    ),
    [token, setToken] = useState("");
  const [page, navigate] = useState<"path" | "characters">("path"),
    [id, select] = useState(""),
    [overlay, show] = useState<Overlay | null>(null);
  const [busy, working] = useState(false),
    [error, fail] = useState(""),
    [collapsed, collapse] = useState(false),
    [inspected, inspect] = useState(true);
  const [conflict, setConflict] = useState(false);
  async function connect() {
    working(true);
    fail("");
    try {
      const account = {
        origin: httpsOrigin(origin.trim()),
        token: token.trim(),
      };
      const snapshot = await request<Studio>(account, "studio/path");
      localStorage.setItem("avelius-origin", account.origin);
      authorize(account);
      update(snapshot);
      setToken("");
      select(snapshot.draft.steps.find((s) => s.kind === "practice")?.id ?? "");
    } catch (e) {
      fail(message(e));
    } finally {
      working(false);
    }
  }
  function message(e: unknown) {
    return e instanceof Error ? e.message : "Could not reach the workspace.";
  }
  function open(o: Overlay) {
    document.querySelector("[data-opener]")?.removeAttribute("data-opener");
    document.activeElement?.setAttribute("data-opener", "true");
    show(o);
    fail("");
  }
  function close() {
    show(null);
    fail("");
  }
  async function reload() {
    if (!access) return;
    working(true);
    try {
      update(await request<Studio>(access, "studio/path"));
      close();
      setConflict(false);
    } catch (e) {
      fail(message(e));
    } finally {
      working(false);
    }
  }
  async function save(draft: Draft) {
    if (!studio || !access || busy) return;
    working(true);
    fail("");
    try {
      const next = await request<Studio>(access, "studio/path", "PUT", {
        base_revision: studio.revision,
        draft,
      });
      update(next);
      close();
    } catch (e) {
      // A save can commit before its HTTP response is lost.
      try {
        const head = await request<Studio>(access, "studio/path");
        if (sameDraft(head.draft, draft)) {
          update(head);
          close();
          return;
        }
        setConflict(head.revision !== studio.revision);
      } catch {
        /* The editor retains the submitted values. */
      }
      fail(message(e));
    } finally {
      working(false);
    }
  }
  async function publish() {
    if (!studio || !access || busy) return;
    working(true);
    fail("");
    try {
      const result = await request<{ draft_revision: number }>(
        access,
        "studio/path/publications",
        "POST",
        { draft_revision: studio.revision },
      );
      update({ ...studio, published_revision: result.draft_revision });
      close();
    } catch (e) {
      setConflict(e instanceof APIError && e.status === 409);
      fail(message(e));
    } finally {
      working(false);
    }
  }
  if (!studio || !access)
    return (
      <main className="entry">
        <div className="entry-card">
          <img src="/wordmark.svg" alt="Avelios" className="brand" />
          <h1>Case Studio</h1>
          <p>Connect to your educator workspace.</p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void connect();
            }}
          >
            <fieldset disabled={busy}>
              <label>
                API origin
                <input
                  required
                  type="url"
                  placeholder="https://your-host"
                  value={origin}
                  onChange={(e) => setOrigin(e.target.value)}
                />
              </label>
              <label>
                Educator access token
                <input
                  type="password"
                  autoComplete="off"
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
              </label>
              <ErrorLine message={error} />
              <Button type="submit" tone="primary">
                {busy ? "Connecting…" : "Open workspace"}
              </Button>
            </fieldset>
          </form>
        </div>
      </main>
    );
  const { draft } = studio,
    step = draft.steps.find((s) => s.id === id) ?? draft.steps[0];
  const index = draft.steps.indexOf(step),
    published = studio.published_revision === studio.revision;
  function move(delta: number) {
    const list = [...draft.steps],
      other = index + delta;
    if (!step || step.kind === "exam" || list[other]?.kind !== "practice")
      return;
    [list[index], list[other]] = [list[other], list[index]];
    void save({ ...draft, steps: list });
  }
  function saveStep(s: Step) {
    const steps = draft.steps.filter((i) => i.id !== s.id);
    const old = draft.steps.findIndex((i) => i.id === s.id);
    const exam = steps.findIndex((i) => i.kind === "exam");
    steps.splice(old >= 0 ? old : exam >= 0 ? exam : steps.length, 0, s);
    select(s.id);
    void save({ ...draft, steps });
  }
  function saveCharacter(c: Character) {
    const exists = draft.characters.some((a) => a.id === c.id);
    void save({
      ...draft,
      characters: exists
        ? draft.characters.map((a) => (a.id === c.id ? c : a))
        : [...draft.characters, c],
    });
  }
  const editor = { busy, error, close };
  return (
    <div className={"shell " + (collapsed ? "compact" : "")}>
      <aside>
        <nav>
          {(["path", "characters"] as const).map((p, i) => (
            <button
              title={i ? "Characters" : "Path builder"}
              key={p}
              aria-current={page === p ? "page" : undefined}
              onClick={() => {
                navigate(p);
                fail("");
              }}
            >
              <Icon name={i ? "character" : "path"} />
              <span>{i ? "Characters" : "Path builder"}</span>
            </button>
          ))}
        </nav>
        <button
          className="account"
          title="Disconnect"
          onClick={() => {
            authorize(null);
            update(null);
            setConflict(false);
            fail("");
            show(null);
          }}
        >
          <b>ED</b>
          <span>
            Educator<small>Educator workspace</small>
          </span>
        </button>
      </aside>
      <div className="main-column">
        <header className="topbar">
          <Button
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => collapse(!collapsed)}
          >
            <Icon name="sidebar" />
          </Button>
          <span>Case Studio</span>
          <span aria-hidden="true">›</span>
          <strong>{page === "path" ? "Path builder" : "Characters"}</strong>
          <div className="toolbar-actions">
            {page === "path" ? (
              <>
                <span className="state">
                  <i />
                  {published ? "Published" : "Draft"}
                </span>
                <Button onClick={() => open({ type: "preview" })}>
                  <Icon name="eye" />
                  Learner preview
                </Button>
                <Button
                  tone="primary"
                  disabled={busy || published || !draft.steps.length}
                  onClick={() => open({ type: "publish" })}
                >
                  <Icon name="publish" />
                  Publish path
                </Button>
                <Button
                  aria-label={inspected ? "Hide inspector" : "Show inspector"}
                  onClick={() => inspect(!inspected)}
                >
                  <Icon name="inspector" />
                </Button>
              </>
            ) : (
              <Button
                tone="primary"
                onClick={() =>
                  open({
                    type: "character",
                    value: {
                      id: crypto.randomUUID(),
                      name: "",
                      voice_key: studio.voices[0]?.key ?? "",
                      portrait_key: "neutral",
                      attitude: "Open",
                      difficulty: "Introductory",
                    },
                  })
                }
              >
                ＋ Add character
              </Button>
            )}
          </div>
        </header>
        <main className="workspace">
          <h1>{page === "path" ? draft.title : "Characters"}</h1>
          {!overlay && <ErrorLine message={error} />}
          {conflict && !overlay && (
            <Button onClick={() => void reload()}>Reload saved draft</Button>
          )}
          {page === "path" ? (
            <PathBuilder
              studio={studio}
              step={step}
              inspected={inspected}
              busy={busy}
              choose={(id) => {
                select(id);
                inspect(true);
              }}
              move={move}
              edit={() => step && open({ type: "step", value: step })}
              add={() =>
                open({
                  type: "step",
                  value: {
                    id: crypto.randomUUID(),
                    kind: "practice",
                    title: "",
                    topic: "",
                    character_id: draft.characters[0].id,
                    difficulty: draft.characters[0].difficulty,
                    objectives: [],
                  },
                })
              }
            />
          ) : (
            <Characters
              studio={studio}
              edit={(value) => open({ type: "character", value })}
            />
          )}
        </main>
      </div>
      {overlay?.type === "step" && (
        <StepEditor
          studio={studio}
          initial={overlay.value}
          save={saveStep}
          {...editor}
        />
      )}
      {overlay?.type === "character" && (
        <CharacterEditor
          studio={studio}
          initial={overlay.value}
          save={saveCharacter}
          {...editor}
        />
      )}
      {overlay?.type === "preview" && <Preview studio={studio} selected={step?.id} close={close} />}
      {overlay?.type === "publish" && (
        <Modal
          title="Publish this path?"
          detail="Learners will see this step order and these character assignments. Exam criteria are revealed after the call."
          busy={busy}
          close={close}
        >
          <ErrorLine message={error} />
          <footer>
            <Button disabled={busy} onClick={close}>
              Cancel
            </Button>
            <Button
              disabled={busy}
              tone="primary"
              onClick={() => void publish()}
            >
              {busy ? "Publishing…" : "Publish path"}
            </Button>
          </footer>
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
