export type Difficulty = "Introductory" | "Intermediate" | "Challenging";
export type Character = {
  id: string;
  name: string;
  portrait_key: string;
  voice_key: string;
  attitude: string;
  difficulty: Difficulty;
};
export type Step = {
  id: string;
  kind: "practice" | "exam";
  title: string;
  topic: string;
  character_id: string;
  difficulty: Difficulty;
  objectives: string[];
};
export type Draft = { title: string; characters: Character[]; steps: Step[] };
export type Studio = {
  revision: number;
  published_revision: number | null;
  draft: Draft;
  voices: { key: string; label: string }[];
};
const apiBase = "https://doubleu.team/v1/";
export const portraitKeys = ["daniel", "leyla", "mara", "jonas", "eva"];
export const difficulties: Difficulty[] = [
  "Introductory",
  "Intermediate",
  "Challenging",
];

export class APIError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function request<T>(
  route: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const result = await fetch(apiBase + route, {
    method,
    cache: "no-store",
    redirect: "error",
    credentials: "omit",
    signal: AbortSignal.timeout(15000),
    headers: {
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!result.ok) {
    const payload = await result.json().catch(() => null);
    const fields = payload?.error?.fields
      ?.map((e: { path: string; message: string }) => e.path + " " + e.message)
      .join(" · ");
    throw new APIError(
      result.status,
      [
        payload?.error?.message ||
          (result.status === 503
            ? "The workspace is temporarily unavailable."
            : "Request failed (" + result.status + ")."),
        fields,
      ]
        .filter(Boolean)
        .join(" "),
    );
  }
  return result.json();
}
export function sameDraft(a: Draft, b: Draft): boolean {
  function normalize(value: unknown): unknown {
    if (Array.isArray(value)) return value.map(normalize);
    if (value && typeof value === "object")
      return Object.fromEntries(
        Object.entries(value)
          .sort(([x], [y]) => x.localeCompare(y))
          .map(([k, v]) => [k, normalize(v)]),
      );
    return value;
  }
  return JSON.stringify(normalize(a)) === JSON.stringify(normalize(b));
}
