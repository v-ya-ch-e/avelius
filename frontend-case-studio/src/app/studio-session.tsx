"use client"

import { usePathname, useRouter } from "next/navigation"
import { createContext, useCallback, useContext, useEffect, useRef, useState, useTransition, type ReactNode } from "react"
import { StudioNotification, StudioNotifications } from "@/components/studio-notifications"
import { Button } from "@/components/ui/button"
import { StudioAuthScreen } from "@/features/auth"
import type { PendingStepEdit } from "@/features/steps/model"
import type { CourseDetailsEdits } from "@/features/workspace/course-details"
import { WorkspaceShell } from "@/features/workspace/shell"
import { builderHref } from "@/features/workspace/shared"
import {
  createStudioAuthentication, openLegacyStudio, openStudio, StudioError,
  type StudioAccount, type StudioApi,
} from "@/lib/api"
import { summarizeCourseDraft, type Character, type DraftView, type Workspace } from "@/lib/contracts"
import { StudioStartup } from "./workspace-loading"
import { coursesLocationFor, readCoursesLocation, writeCoursesLocation, type CoursesLocation } from "./course-location"
import { readEditorLocation, writeEditorLocation, type EditorLocation } from "./editor-location"
import { serializeStudioAuth, synchronizeStudioSession, type SessionChange } from "./studio-session-sync"
import { StudioLegacySignIn } from "./studio-legacy-sign-in"

export type StepEdits = PendingStepEdit
type Pending =
  | { kind: "step"; pathId: string; editing: string | null; draft: StepEdits }
  | { kind: "character"; initial: Character; value: Character; isNew: boolean }
  | { kind: "course-details"; pathId: string; details: CourseDetailsEdits }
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
  readEditor: () => EditorLocation | null
  rememberEditor: (location: EditorLocation | null) => void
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
  if (pathname && !["/", "/paths", "/builder", "/characters", "/attempts", "/results"].includes(pathname.replace(/\/$/, "") || "/")) {
    return children
  }
  return <StudioWorkspaceSession pathname={pathname}>{children}</StudioWorkspaceSession>
}

function StudioWorkspaceSession({ pathname, children }: { pathname: string | null; children: ReactNode }) {
  const { replace } = useRouter()
  const [returningToCourses, startNavigation] = useTransition()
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
  function readEditor() {
    return owner.current && isCurrent?.() ? readEditorLocation(owner.current) : null
  }
  function rememberEditor(location: EditorLocation | null) {
    if (owner.current && isCurrent?.()) writeEditorLocation(owner.current, location)
  }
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

  const returnToCourses = useCallback(() => {
    startNavigation(() => replace("/paths/"))
  }, [replace, startNavigation])

  const beginWorkspace = useCallback((forget: boolean) => {
    cancelWorkspace()
    const next = { generation: generation.current, controller: new AbortController() }
    request.current = next
    setSession(null)
    setCoursesLocation(null)
    if (forget) {
      if (owner.current) {
        writeCoursesLocation(owner.current.mode, owner.current.subject, null)
        writeEditorLocation(owner.current, null)
      }
      owner.current = null
      remember(null)
    }
    return next
  }, [cancelWorkspace])

  const attach = useCallback(async (source: WorkspaceSource, opening: WorkspaceRequest, explicitSignIn = false) => {
    const isCurrent = () => opening.generation === generation.current &&
      !opening.controller.signal.aborted && (source.mode === "legacy" ||
        (tabs.current?.current()?.id ?? null) === (source.marker?.id ?? null))
    const options: Parameters<typeof openStudio>[1] = {
      isCurrent,
      signal: opening.controller.signal,
      onObjectLost: ({ kind, id }) => {
        if (!isCurrent()) return
        remember(null)
        if (owner.current) writeEditorLocation(owner.current, null)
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
    const previousOwner = owner.current
    const ownerChanged = previousOwner !== null && (previousOwner.mode !== source.mode || previousOwner.subject !== subject)
    if (!previousOwner || ownerChanged) remember(null)
    else remember(value => value?.kind === "course-details" &&
      !next.workspace.paths.some(path => path.path_id === value.pathId) ? null : value)
    if (ownerChanged) writeCoursesLocation(previousOwner.mode, previousOwner.subject, null)
    const freshNavigation = explicitSignIn || ownerChanged
    if (freshNavigation) {
      writeEditorLocation({ mode: source.mode, subject }, null)
      returnToCourses()
    }
    owner.current = { mode: source.mode, subject }
    live.current = next.api
    setCoursesLocation(freshNavigation ? "catalogue" : readCoursesLocation(source.mode, next.workspace))
    if (source.mode === "legacy") {
      legacyCredential(source.token.trim())
      setSession({ ...next, isCurrent, mode: "legacy", account: null })
    } else {
      legacyCredential(null)
      setSession({ ...next, isCurrent, mode: "account", account: source.account })
    }
  }, [beginWorkspace, returnToCourses])

  const authClient = useCallback(() => authentication.current ??= createStudioAuthentication(), [])

  const restore = useCallback(async function restoreSession(marker: SessionChange | null) {
    const opening = beginWorkspace(marker?.signedOut === true)
    if (marker?.signedOut) returnToCourses()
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
  }, [attach, authClient, beginWorkspace, chooseLegacy, returnToCourses])

  const enterLegacy = useCallback(async (token: string, explicitSignIn = false) => {
    const opening = beginWorkspace(false)
    setProblem(undefined)
    try {
      await attach({ mode: "legacy", token }, opening, explicitSignIn)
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
        await attach({ mode: "account", account: result.account, marker: result.marker }, result.opening, true)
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
      returnToCourses()
      setProblem(undefined)
      return
    }
    if (writeInFlight.current || !tabs.current) return
    const sync = tabs.current
    const previousOwner = owner.current
    writeInFlight.current = true
    const closing = beginWorkspace(true)
    returnToCourses()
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
  }, [authClient, beginWorkspace, returnToCourses, session?.mode])

  function recordPath(saved: DraftView) {
    const summary = summarizeCourseDraft(saved)
    setSession((active) => {
      if (!active || active.api !== session?.api) return active
      const { paths } = active.workspace
      const exists = paths.some(row => row.path_id === summary.path_id)
      return {
        ...active,
        workspace: {
          ...active.workspace,
          available_path_ids: active.workspace.available_path_ids.filter(id => id !== summary.path_id),
          paths: exists ? paths.map(row => row.path_id === summary.path_id ? summary : row) : [...paths, summary],
        },
      }
    })
  }
  return (
    <StudioNotifications>
      <StudioStartup active={restoring || (session !== null && returningToCourses)} />
      {staleAssets && (
        <StudioNotification kind="info" message="A new Studio build is available."
          detail={pending ? "Finish or discard your open edit before reloading." : undefined}
          action={<Button size="sm" disabled={!!pending} onClick={() => location.reload()}>
            Reload Studio
          </Button>} />
      )}
      {session ? !returningToCourses && (
        <Context.Provider key={accessGeneration} value={{ ...session, signOut, pending, remember: rememberEdit, recordPath,
          resumeCoursesHref, rememberCoursesLocation, readEditor, rememberEditor }}>
          <WorkspaceShell pathname={pathname} account={session.account ?? { display_name: session.workspace.display_name }} onSignOut={signOut}
            resumeCourseHref={resumeCoursesHref ?? "/paths/"}>
            {children}
          </WorkspaceShell>
        </Context.Provider>
      ) : !restoring && (legacyOpen ? (
        <StudioLegacySignIn onSignIn={token => enterLegacy(token, true)} sessionError={problem?.message}
          localAccountUrl={process.env.NEXT_PUBLIC_STUDIO_LOCAL_ACCOUNT_URL}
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
