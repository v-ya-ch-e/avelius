const syncKey = "avelius.studio.session-change"

type SessionState = { signedOut: boolean; pendingUntil?: number; logoutUnconfirmed?: boolean }
export type SessionChange = SessionState & { id: string }

function sessionChange(value: unknown): SessionChange | null {
  if (!value || typeof value !== "object" || !("id" in value) || typeof value.id !== "string" ||
    !("signedOut" in value) || typeof value.signedOut !== "boolean") return null
  const pendingUntil = "pendingUntil" in value && typeof value.pendingUntil === "number" && Number.isFinite(value.pendingUntil)
    ? value.pendingUntil : undefined
  const logoutUnconfirmed = "logoutUnconfirmed" in value && value.logoutUnconfirmed === true
  return { id: value.id, signedOut: value.signedOut, pendingUntil, logoutUnconfirmed }
}

function readChange() {
  try { return sessionChange(JSON.parse(localStorage.getItem(syncKey) ?? "null")) }
  catch { return null }
}

export function synchronizeStudioSession(onChange: (change: SessionChange) => void) {
  let latest = readChange()
  let channel: BroadcastChannel | undefined
  try { channel = new BroadcastChannel(syncKey) } catch { /* Storage remains a fallback. */ }

  function receive(change: SessionChange | null) {
    if (!change || change.id === latest?.id) return
    latest = change
    onChange(change)
  }
  function readLatest() { receive(readChange()) }
  function onStorage(event: StorageEvent) { if (event.key === syncKey) readLatest() }
  function onMessage(event: MessageEvent) { receive(readChange() ?? sessionChange(event.data)) }
  channel?.addEventListener("message", onMessage)
  window.addEventListener("storage", onStorage)
  window.addEventListener("pageshow", readLatest)

  return {
    current: () => readChange() ?? latest,
    publish(state: SessionState) {
      const change: SessionChange = { id: crypto.randomUUID(), ...state }
      latest = change
      try { localStorage.setItem(syncKey, JSON.stringify(change)) } catch { /* Broadcast still works. */ }
      channel?.postMessage(change)
      return change
    },
    close() {
      channel?.close()
      window.removeEventListener("storage", onStorage)
      window.removeEventListener("pageshow", readLatest)
    },
  }
}

export async function serializeStudioAuth<T>(action: () => Promise<T>): Promise<T> {
  if (!navigator.locks) return action()
  return await navigator.locks.request(syncKey, action)
}
