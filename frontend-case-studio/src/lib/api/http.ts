import { z } from "zod";
import type { FieldIssue } from "../contracts";

const messages: Record<number, string> = {
  0: "The connection was interrupted. Check your connection and try again.",
  401: "Sign in to continue.",
  403: "Educator access is required.",
  404: "This item is unavailable to this workspace.",
  409: "The saved version has changed. Review the current version before trying again.",
  422: "Check the indicated fields.",
  429: "The service is busy. Wait before trying again.",
  502: "The service returned an unexpected response. Reload to try again.",
  503: "The service is unavailable. Try again shortly.",
};
const fieldSchema = z.object({
  path: z.string().max(512).regex(/^(\/[a-zA-Z\d_~-]+)*$/),
  code: z.string().max(80),
  message: z.string().max(500),
});
const envelope = z.object({error: z.object({
  code: z.string().regex(/^[a-z\d_]{1,80}$/),
  fields: z.array(fieldSchema).max(128),
  current_revision: z.int().nonnegative().optional(),
})});

export class StudioError extends Error {
  constructor(
    readonly status: number, readonly code = "request_failed", readonly fields: FieldIssue[] = [],
    readonly currentRevision?: number, readonly retryAt?: number, message?: string,
  ) {
    super(message ?? (code === "csrf_rejected"
      ? "Your browser could not confirm the Case Studio address. Open Case Studio directly in your browser and try again."
      : messages[status] ?? "The request could not be completed."));
    this.name = "StudioError";
  }
}
export function requireMatch(ok: boolean): asserts ok {
  if (!ok) throw new StudioError(502, "response_mismatch");
}
export function resourceId(value: string) {
  if (!z.guid().safeParse(value).success) throw new StudioError(404, "invalid_id");
  return value;
}
export function positive(value: number) {
  if (!Number.isSafeInteger(value) || value < 1) throw new StudioError(422, "invalid_revision");
  return value;
}
export function decode<T>(schema: z.ZodType<T>, value: unknown, input = false): T {
  const result = schema.safeParse(value);
  if (result.success) return result.data;
  if (!input) throw new StudioError(502, "invalid_response");
  throw new StudioError(422, "invalid_fields", result.error.issues.map(issue => ({
    path: "/" + issue.path.join("/"), code: "invalid", message: "Check this field.",
  })));
}
export type AccessLost = (status: 401 | 403) => void;

/** A same-origin cookie transport with one lifetime for each workspace identity. */
export class StudioTransport {
  #legacyToken?: string;
  #lifetime = new AbortController();
  #retryAt = new Map<string, number>();
  constructor(private options: { onAccessLost?: AccessLost; isCurrent?: () => boolean } = {}, legacyToken?: string) {
    const { protocol, hostname } = window.location;
    const isLoopback = ["localhost", "127.0.0.1", "[::1]"].includes(hostname);
    if (protocol !== "https:" && !(protocol === "http:" && isLoopback)) {
      throw new StudioError(403, "tls_required", [], undefined, undefined, "Open Case Studio over HTTPS to sign in.");
    }
    if (legacyToken !== undefined) {
      const token = legacyToken.trim();
      if (!token || /\s/.test(token)) throw new StudioError(401, "invalid_credential", [], undefined, undefined,
        "Enter a current educator credential to continue.");
      this.#legacyToken = token;
    }
  }
  close() {
    this.#legacyToken = undefined;
    this.#lifetime.abort();
    this.#retryAt.clear();
  }
  #checkCurrent() {
    if (this.options.isCurrent?.() === false) throw new DOMException("Session changed", "AbortError");
  }
  async #request<T>(
    path: string, method: string, body: unknown, signal: AbortSignal | undefined,
    read: (response: Response) => Promise<T>, idempotencyKey?: string,
  ): Promise<T> {
    if (this.#lifetime.signal.aborted) throw new StudioError(401);
    this.#checkCurrent();
    const key = method + " " + path.split("?")[0];
    const until = this.#retryAt.get(key);
    if (until && until > Date.now()) throw new StudioError(429, "rate_limited", [], undefined, until);
    this.#retryAt.delete(key);
    const timeout = AbortSignal.timeout(20000);
    const combined = AbortSignal.any([this.#lifetime.signal, timeout, ...(signal ? [signal] : [])]);
    const studioWrite = !this.#legacyToken && method !== "GET";
    try {
      combined.throwIfAborted();
      const response = await fetch(path, {
        method, mode: "same-origin", redirect: "error", cache: "no-store",
        credentials: this.#legacyToken ? "omit" : "same-origin",
        // WebKit serializes Origin as null on same-origin writes with no-referrer.
        referrerPolicy: studioWrite ? "strict-origin" : "no-referrer", signal: combined,
        headers: {
          ...(this.#legacyToken ? { Authorization: "Bearer " + this.#legacyToken }
            : studioWrite ? { "X-Avelius-Studio": "1" } : {}),
          ...(body === undefined ? {} : { "Content-Type": "application/json" }),
          ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}),
        },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      combined.throwIfAborted();
      this.#checkCurrent();
      if (!response.ok) {
        const parsed = envelope.safeParse(await response.json().catch(() => null));
        combined.throwIfAborted();
        this.#checkCurrent();
        const error = parsed.success ? parsed.data.error : undefined;
        let retryAt: number | undefined;
        if (response.status === 429) {
          const seconds = Number(response.headers.get("Retry-After"));
          retryAt = Date.now() + (Number.isFinite(seconds) && seconds > 0 ? seconds : 1) * 1000;
          this.#retryAt.set(key, retryAt);
        }
        if ((response.status === 401 || (response.status === 403 && error?.code !== "csrf_rejected")) && this.options.onAccessLost) {
          this.close();
          this.options.onAccessLost(response.status);
        }
        throw new StudioError(response.status, error?.code, error?.fields, error?.current_revision, retryAt);
      }
      const result = await read(response);
      combined.throwIfAborted();
      this.#checkCurrent();
      return result;
    } catch (error) {
      if (error instanceof StudioError) throw error;
      if (error instanceof DOMException && error.name === "AbortError") throw error;
      if (timeout.aborted) throw new StudioError(503, "timeout");
      if (combined.aborted) throw new DOMException("Request cancelled", "AbortError");
      throw new StudioError(0, "connection_lost");
    }
  }
  json<T>(path: string, schema: z.ZodType<T>, signal?: AbortSignal, method = "GET", body?: unknown, idempotencyKey?: string) {
    return this.#request(path, method, body, signal, async response => {
      const value: unknown = await response.json().catch(error => {
        if (error instanceof SyntaxError) throw new StudioError(502, "invalid_json");
        throw error;
      });
      return decode(schema, value);
    }, idempotencyKey);
  }
  empty(path: string, signal?: AbortSignal, method = "POST") {
    return this.#request(path, method, undefined, signal, async response => {
      requireMatch(response.status === 204);
    });
  }
}
