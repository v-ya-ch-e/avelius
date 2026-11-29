"use client"

import { usePathname } from "next/navigation"
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react"
import { StudioNotification, StudioNotifications } from "@/components/studio-notifications"
import { Button } from "@/components/ui/button"
import { StudioAuthScreen } from "@/features/auth"
import { WorkspaceShell } from "@/features/workspace/shell"
import { builderHref } from "@/features/workspace/shared"
import {
  createStudioAuthentication, openLegacyStudio, openStudio, StudioError,
  type StudioAccount, type StudioApi,
} from "@/lib/api"
import type { Character, DraftView, PathDraft, Workspace } from "@/lib/contracts"
import { StudioStartup } from "./workspace-loading"
import { coursesLocationFor, readCoursesLocation, writeCoursesLocation, type CoursesLocation } from "./course-location"
import { serializeStudioAuth, synchronizeStudioSession, type SessionChange } from "./studio-session-sync"
import { StudioLegacySignIn } from "./studio-legacy-sign-in"

export type StepEdits = { opened: DraftView; pending: PathDraft; stepId: string }
type Pending =
  | { kind: "step"; pathId: string; editing: string | null; draft: StepEdits }
  | { kind: "character"; initial: Character; value: Character; isNew: boolean }
type Identity = { api: StudioApi; workspace: Workspace; isCurrent: () => boolean } & (
  { mode: "account"; account: StudioAccount } | { mode: "legacy"; account: null }
)
type WorkspaceSource = { mode: "account"; account: StudioAccount; marker: SessionChange | null } | { mode: "legacy"; token: string }
type WorkspaceRequest = { generation: number; controller: AbortController }
type SessionProblem = { message: string; retry?: "restore" | "logout" | "legacy" }
type Authentication = ReturnType<typeof createStudioAuthentication>
const unconfirmedLogout: SessionProblem = {
  message: "You signed out of this browser. We couldn't confirm server sign-out. Try again.", retry: "logout",
}
const legacyStorageKey = "avelius.studio.session"
function legacyCredential(value?: string | null) {
  try {
    if (value === undefined) return sessionStorage.getItem(legacyStorageKey)
    if (value === null) sessionStorage.removeItem(legacyStorageKey)
    else sessionStorage.setItem(legacyStorageKey, value)
  } catch { /* Legacy access still works in memory if tab storage is unavailable. */ }
  return null
}
type Session = Identity & {
  signOut: () => void
  recordPath: (saved: DraftView) => void
  resumeCoursesHref: string | null
  rememberCoursesLocation: (location: CoursesLocation) => void
  pending: Pending | null
  remember: (pending: Pending | null) => void
}
const Context = createContext<Session | null>(null)
export function useStudio() {
  const context = useContext(Context)
  if (!context) throw new Error("Educator session required")
  return context
}
export function StudioSession({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  if (pathname && !["/", "/paths", "/builder", "/characters", "/attempts"].includes(pathname.replace(/\/$/, "") || "/")) {
    return children
  }
  return <StudioWorkspaceSession pathname={pathname}>{children}</StudioWorkspaceSession>
}

function StudioWorkspaceSession({ pathname, children }: { pathname: string | null; children: ReactNode }) {
  const [accessGeneration, setAccessGeneration] = useState(0)
  const [session, setSession] = useState<Identity | null>(null)
  const [coursesLocation, setCoursesLocation] = useState<CoursesLocation | null>(null)
  const [restoring, setRestoring] = useState(true)
  const [pending, remember] = useState<Pending | null>(null)
  const [problem, setProblem] = useState<SessionProblem>()
  const [busy, setBusy] = useState(false)
  const [legacyOpen, setLegacyOpen] = useState(false)
  const [accountsUnavailable, setAccountsUnavailable] = useState(false)
  const [staleAssets, setStaleAssets] = useState(false)
  const owner = useRef<{ mode: Identity["mode"]; subject: string } | null>(null)
  const generation = useRef(0)
  const live = useRef<StudioApi | null>(null)
  const request = useRef<WorkspaceRequest | null>(null)
  const waiting = useRef<number | undefined>(undefined)
  const writeInFlight = useRef(false)
  const authentication = useRef<Authentication | null>(null)
  const tabs = useRef<ReturnType<typeof synchronizeStudioSession> | null>(null)
  const legacyPreferred = useRef(false)
  const lastCoursesLocation = session ? coursesLocationFor(coursesLocation, session.workspace) : null
  const resumeCoursesHref = lastCoursesLocation === "catalogue" ? "/paths/" : lastCoursesLocation
    ? builderHref(lastCoursesLocation.pathId, lastCoursesLocation.stepId, lastCoursesLocation.lessonId) : null
  const educatorId = session?.workspace.educator_id
  const mode = session?.mode
  const isCurrent = session?.isCurrent
  const currentApi = session?.api
  const rememberEdit = useCallback((value: Pending | null) => {
    if (currentApi && currentApi === live.current) remember(value)
  }, [currentApi])
  const rememberCoursesLocation = useCallback((location: CoursesLocation) => {
    if (!currentApi || currentApi !== live.current) return
    setCoursesLocation(current => {
      if (current && current !== "catalogue" && location !== "catalogue" && current.pathId === location.pathId &&
        current.lessonId === location.lessonId && current.stepId === location.stepId) return current
      return location
    })
  }, [currentApi])
  useEffect(() => {
    if (mode && educatorId && isCurrent?.()) writeCoursesLocation(mode, educatorId, lastCoursesLocation)
  }, [mode, educatorId, isCurrent, lastCoursesLocation])
  useEffect(() => {
    const detect = (e: Event) => {
      const target = e.target
      if (
        (target instanceof HTMLScriptElement &&
          new URL(target.src, location.href).pathname.startsWith("/_next/")) ||
        (target instanceof HTMLLinkElement &&
          new URL(target.href, location.href).pathname.startsWith("/_next/")) ||
        (e instanceof PromiseRejectionEvent &&
          /ChunkLoadError|Loading chunk .*failed/i.test(
            String(e.reason?.name) + " " + String(e.reason?.message),
          ))
      )
        setStaleAssets(true)
    }
    window.addEventListener("error", detect, true)
    window.addEventListener("unhandledrejection", detect)
    return () => {
      window.removeEventListener("error", detect, true)
      window.removeEventListener("unhandledrejection", detect)
    }
  }, [])
  const cancelWorkspace = useCallback(() => {
    window.clearTimeout(waiting.current)
    request.current?.controller.abort()
    live.current?.close()
    live.current = null
    generation.current++
  }, [])

  const chooseLegacy = useCallback((open: boolean) => {
    legacyPreferred.current = open
    setLegacyOpen(open)
  }, [])

  const beginWorkspace = useCallback((forget: boolean) => {
    cancelWorkspace()
    const next = { generation: generation.current, controller: new AbortController() }
    request.current = next
    setSession(null)
    setCoursesLocation(null)
    if (forget) {
      if (owner.current) writeCoursesLocation(owner.current.mode, owner.current.subject, null)
      owner.current = null
      remember(null)
    }
    return next
  }, [cancelWorkspace])

  const attach = useCallback(async (source: WorkspaceSource, opening: WorkspaceRequest) => {
    const isCurrent = () => opening.generation === generation.current &&
      !opening.controller.signal.aborted && (source.mode === "legacy" ||
        (tabs.current?.current()?.id ?? null) === (source.marker?.id ?? null))
    const options: Parameters<typeof openStudio>[1] = {
      isCurrent,
      signal: opening.controller.signal,
      onObjectLost: ({ kind, id }) => {
        if (!isCurrent()) return
        remember(null)
        if (kind === "path") {
          setCoursesLocation(location => location && location !== "catalogue" && location.pathId === id ? null : location)
          setSession(active => active && {
            ...active,
            workspace: {
              ...active.workspace,
              current_path_id: active.workspace.current_path_id === id ? null : active.workspace.current_path_id,
              paths: active.workspace.paths.filter(row => row.path_id !== id),
            },
          })
        }
        setAccessGeneration(n => n + 1)
      },
      onAccessLost: status => {
        if (!isCurrent()) return
        if (source.mode === "legacy") legacyCredential(null)
        beginWorkspace(status === 403)
        setProblem({ message: status === 403 ? new StudioError(status).message : source.mode === "legacy"
          ? "Enter a current educator credential to continue." : "Your session expired. Sign in again to continue." })
        setRestoring(false)
      },
    }
    const next = source.mode === "legacy" ? await openLegacyStudio(source.token, options) : await openStudio(source.account, options)
    if (!isCurrent()) {
      next.api.close()
      return
    }
    const subject = next.workspace.educator_id
    if (source.mode !== owner.current?.mode || subject !== owner.current.subject) remember(null)
    owner.current = { mode: source.mode, subject }
    live.current = next.api
    setCoursesLocation(readCoursesLocation(source.mode, next.workspace))
    if (source.mode === "legacy") {
      legacyCredential(source.token.trim())
      setSession({ ...next, isCurrent, mode: "legacy", account: null })
    } else {
      legacyCredential(null)
      setSession({ ...next, isCurrent, mode: "account", account: source.account })
    }
  }, [beginWorkspace])

  const authClient = useCallback(() => authentication.current ??= createStudioAuthentication(), [])

  const restore = useCallback(async function restoreSession(marker: SessionChange | null) {
    const opening = beginWorkspace(marker?.signedOut === true)
    setProblem(undefined)
    const delay = (marker?.pendingUntil ?? 0) - Date.now()
    if (delay > 0) {
      setRestoring(true)
      waiting.current = window.setTimeout(() => { void restoreSession(tabs.current?.current() ?? null) }, delay)
      return
    }
    if (marker?.signedOut) {
      if (marker.logoutUnconfirmed) setProblem(unconfirmedLogout)
      setRestoring(false)
      return
    }
    setRestoring(true)
    try {
      const account = await authClient().session(opening.controller.signal)
      if (opening.generation === generation.current) await attach({ mode: "account", account, marker }, opening)
    } catch (error) {
      if (opening.generation !== generation.current) return
      if (error instanceof StudioError && error.status === 401) return
      if (error instanceof StudioError && error.status === 404) {
        setAccountsUnavailable(true)
        chooseLegacy(true)
        return
      }
      if (error instanceof StudioError && error.status === 403) {
        beginWorkspace(true)
        setRestoring(false)
        setProblem({ message: error.message })
        return
      }
      setProblem({ message: error instanceof Error ? error.message : "Workspace unavailable.", retry: "restore" })
    } finally {
      if (opening.generation === generation.current) setRestoring(false)
    }
  }, [attach, authClient, beginWorkspace, chooseLegacy])

  const enterLegacy = useCallback(async (token: string) => {
    const opening = beginWorkspace(false)
    setProblem(undefined)
    try {
      await attach({ mode: "legacy", token }, opening)
    } catch (error) {
      if (opening.generation !== generation.current) return
      if (error instanceof StudioError && (error.status === 401 || error.status === 403)) legacyCredential(null)
      throw error
    } finally {
      if (opening.generation === generation.current) setRestoring(false)
    }
  }, [attach, beginWorkspace])

  const resumeLegacy = useCallback((token: string) => {
    chooseLegacy(true)
    setRestoring(true)
    void enterLegacy(token).catch(error => setProblem({
      message: error instanceof Error ? error.message : "Workspace unavailable.",
      retry: legacyCredential() ? "legacy" : undefined,
    }))
  }, [chooseLegacy, enterLegacy])

  useEffect(() => {
    const sync = synchronizeStudioSession(change => { if (!legacyPreferred.current) void restore(change) })
    tabs.current = sync
    queueMicrotask(() => {
      if (tabs.current !== sync) return
      const token = legacyCredential()
      if (token) resumeLegacy(token)
      else void restore(sync.current())
    })
    return () => {
      tabs.current = null
      sync.close()
      cancelWorkspace()
      authentication.current?.close()
      authentication.current = null
      writeInFlight.current = false
    }
  }, [restore, resumeLegacy, cancelWorkspace])

  const authenticate = useCallback(async (write: (client: Authentication, signal: AbortSignal) => Promise<StudioAccount>) => {
    if (writeInFlight.current) return
    const sync = tabs.current
    if (!sync) return
    writeInFlight.current = true
    setBusy(true)
    setProblem(undefined)
    try {
      const result = await serializeStudioAuth(async () => {
        if (tabs.current !== sync) return
        const opening = beginWorkspace(false)
        const prior = sync.current()
        const previousState = { signedOut: prior?.signedOut ?? false, logoutUnconfirmed: prior?.logoutUnconfirmed }
        const changing = sync.publish({ ...previousState, pendingUntil: Date.now() + 25_000 })
        try {
          const account = await write(authClient(), opening.controller.signal)
          if (tabs.current !== sync || opening.generation !== generation.current || sync.current()?.id !== changing.id) return
          return { account, opening, marker: sync.publish({ signedOut: false }) }
        } catch (error) {
          if (tabs.current === sync && sync.current()?.id === changing.id) {
            sync.publish(previousState)
            if (previousState.logoutUnconfirmed) setProblem(unconfirmedLogout)
            if (error instanceof StudioError && error.status === 404) {
              setProblem(undefined)
              setAccountsUnavailable(true)
              chooseLegacy(true)
              return
            }
          }
          throw error
        }
      })
      if (!result) return
      try {
        await attach({ mode: "account", account: result.account, marker: result.marker }, result.opening)
      } catch (error) {
        if (result.opening.generation !== generation.current) return
        setProblem({ message: error instanceof Error ? error.message : "Workspace unavailable.", retry: "restore" })
      }
    } finally {
      if (tabs.current === sync) {
        writeInFlight.current = false
        setBusy(false)
      }
    }
  }, [attach, authClient, beginWorkspace, chooseLegacy])

  const signOut = useCallback(() => {
    if (session?.mode === "legacy") {
      legacyCredential(null)
      beginWorkspace(true)
      setProblem(undefined)
      return
    }
    if (writeInFlight.current || !tabs.current) return
    const sync = tabs.current
    const previousOwner = owner.current
    writeInFlight.current = true
    const closing = beginWorkspace(true)
    setProblem(undefined)
    setRestoring(false)
    setBusy(true)
    void serializeStudioAuth(async () => {
      if (tabs.current !== sync || closing.generation !== generation.current) return
      const marker = sync.publish({ signedOut: true, logoutUnconfirmed: true })
      // Remove any location saved by another tab before it saw the sign-out marker.
      if (previousOwner?.mode === "account") writeCoursesLocation("account", previousOwner.subject, null)
      await authClient().logout(closing.controller.signal)
      if (tabs.current === sync && sync.current()?.id === marker.id) sync.publish({ signedOut: true })
    }).catch(() => {
      if (closing.generation === generation.current) setProblem(unconfirmedLogout)
    }).finally(() => {
      if (tabs.current === sync) {
        writeInFlight.current = false
        setBusy(false)
      }
    })
  }, [authClient, beginWorkspace, session?.mode])

  function recordPath(saved: DraftView) {
    const { path_id, draft } = saved
    setSession((active) => {
      if (!active || active.api !== session?.api || active.workspace.paths.some((row) => row.path_id === path_id)) return active
      return {
        ...active,
        workspace: {
          ...active.workspace,
          available_path_ids: active.workspace.available_path_ids.filter((id) => id !== path_id),
          paths: [...active.workspace.paths, { path_id, title: draft.title, description: draft.description,
            practice_count: draft.steps.filter((step) => step.mode === "practice").length,
            exam_count: draft.steps.filter((step) => step.mode === "exam").length, status: "draft" }],
        },
      }
    })
  }
  return (
    <StudioNotifications>
      <StudioStartup active={restoring} />
      {staleAssets && (
        <StudioNotification kind="info" message="A new Studio build is available."
          detail={pending ? "Finish or discard your open edit before reloading." : undefined}
          action={<Button size="sm" disabled={!!pending} onClick={() => location.reload()}>
            Reload Studio
          </Button>} />
      )}
      {session ? (
        <Context.Provider key={accessGeneration} value={{ ...session, signOut, pending, remember: rememberEdit, recordPath, resumeCoursesHref, rememberCoursesLocation }}>
          <WorkspaceShell pathname={pathname} account={session.account ?? { display_name: session.workspace.display_name }} onSignOut={signOut}
            resumeCourseHref={resumeCoursesHref ?? "/paths/"}>
            {children}
          </WorkspaceShell>
        </Context.Provider>
      ) : !restoring && (legacyOpen ? (
        <StudioLegacySignIn onSignIn={enterLegacy} sessionError={problem?.message}
          onRetrySession={problem?.retry === "legacy" ? () => {
            const token = legacyCredential()
            if (token) resumeLegacy(token)
          } : undefined}
          onBack={accountsUnavailable ? undefined : () => {
            legacyCredential(null)
            chooseLegacy(false)
            void restore(tabs.current?.current() ?? null)
          }} />
      ) : (
        <StudioAuthScreen disabled={busy}
          onSignIn={input => authenticate((client, signal) => client.login(input, signal))}
          onRegister={input => authenticate((client, signal) => client.register(input, signal))}
          onLegacyAccess={() => { setProblem(undefined); chooseLegacy(true) }}
          sessionError={problem?.message}
          onRetrySession={problem?.retry === "logout" ? signOut : problem?.retry === "restore"
            ? () => { void restore(tabs.current?.current() ?? null) } : undefined} />
      ))}
    </StudioNotifications>
  )
}
