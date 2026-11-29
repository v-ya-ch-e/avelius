"use client"

import Image from "next/image"
import { usePathname } from "next/navigation"
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react"
import { StudioNotification, StudioNotifications } from "@/components/studio-notifications"
import { StudioThemeToggle } from "@/components/studio-theme"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { WorkspaceShell } from "@/features/workspace/shell"
import { builderHref } from "@/features/workspace/shared"
import { openStudio, StudioError, type StudioApi } from "@/lib/api"
import type { Character, DraftView, PathDraft, Workspace } from "@/lib/contracts"
import { StudioStartup } from "./workspace-loading"
import { courseLocationFor, readCourseLocation, writeCourseLocation, type CourseLocation } from "./course-location"

export type StepEdits = { opened: DraftView; pending: PathDraft; stepId: string }
type Pending =
  | { kind: "step"; pathId: string; editing: string | null; draft: StepEdits }
  | { kind: "character"; initial: Character; value: Character; isNew: boolean }
type Identity = { api: StudioApi; workspace: Workspace }
type Session = Identity & {
  signOut: () => void
  recordPath: (saved: DraftView) => void
  lastCourse: CourseLocation | null
  rememberCourse: (location: CourseLocation) => void
  pending: Pending | null
  remember: (pending: Pending | null) => void
}
const sessionKey = "avelius.studio.session"
function storedCredential(value?: string | null) {
  try {
    if (value === undefined) return sessionStorage.getItem(sessionKey)
    if (value === null) sessionStorage.removeItem(sessionKey)
    else sessionStorage.setItem(sessionKey, value)
  } catch {
    // The workspace still operates when storage is unavailable.
  }
  return null
}
const Context = createContext<Session | null>(null)
export function useStudio() {
  const context = useContext(Context)
  if (!context) throw new Error("Educator session required")
  return context
}
export function StudioSession({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  const [accessGeneration, setAccessGeneration] = useState(0)
  const [session, setSession] = useState<Identity | null>(null)
  const [courseLocation, setCourseLocation] = useState<CourseLocation | null>(null)
  const [restoring, setRestoring] = useState(true)
  const [pending, remember] = useState<Pending | null>(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [credential, setCredential] = useState("")
  const [staleAssets, setStaleAssets] = useState(false)
  const owner = useRef("")
  const generation = useRef(0)
  const live = useRef<StudioApi | null>(null)
  const lastCourse = session ? courseLocationFor(courseLocation, session.workspace) : null
  const educatorId = session?.workspace.educator_id
  const rememberCourse = useCallback((location: CourseLocation) => {
    setCourseLocation(current => current?.pathId === location.pathId && current.lessonId === location.lessonId
      && current.stepId === location.stepId ? current : location)
  }, [])
  useEffect(() => {
    if (educatorId) writeCourseLocation(educatorId, lastCourse)
  }, [educatorId, lastCourse])
  useEffect(
    () => () => {
      generation.current++
      live.current?.close()
    },
    [],
  )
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
  const signOut = useCallback(() => {
    generation.current++
    storedCredential(null)
    writeCourseLocation(owner.current, null)
    setCourseLocation(null)
    live.current?.close()
    live.current = null
    owner.current = ""
    remember(null)
    setError("")
    setCredential("")
    setSession(null)
  }, [])
  const enter = useCallback(async (token: string) => {
    if (!token.trim()) return
    const request = ++generation.current
    setError("")
    setBusy(true)
    try {
      const next = await openStudio(token, {
        onObjectLost: ({ kind, id }) => {
          if (request !== generation.current) return
          remember(null)
          if (kind === "path") {
            setCourseLocation(location => location?.pathId === id ? null : location)
            setSession(
              (active) =>
                active && {
                  ...active,
                  workspace: {
                    ...active.workspace,
                    current_path_id:
                      active.workspace.current_path_id === id ? null : active.workspace.current_path_id,
                    paths: active.workspace.paths.filter((row) => row.path_id !== id),
                  },
                },
            )
          }
          setAccessGeneration((n) => n + 1)
        },
        onAccessLost: (status) => {
          if (request !== generation.current) return
          storedCredential(null)
          writeCourseLocation(owner.current, null)
          setCourseLocation(null)
          setSession(null)
          setCredential("")
          setError(new StudioError(status).message)
          if (status === 403) {
            remember(null)
            owner.current = ""
          }
        },
      })
      if (request !== generation.current) {
        next.api.close()
        return
      }
      if (next.workspace.educator_id !== owner.current) remember(null)
      owner.current = next.workspace.educator_id
      live.current = next.api
      storedCredential(token.trim())
      setCourseLocation(readCourseLocation(next.workspace))
      setSession(next)
      setCredential("")
    } catch (e) {
      if (request === generation.current) {
        if (e instanceof StudioError && (e.status === 401 || e.status === 403)) storedCredential(null)
        setError(e instanceof Error ? e.message : "Workspace unavailable.")
      }
    } finally {
      if (request === generation.current) setBusy(false)
    }
  }, [])
  useEffect(() => {
    let disposed = false
    queueMicrotask(async () => {
      if (disposed) return
      const token = storedCredential()
      if (token) await enter(token)
      if (!disposed) setRestoring(false)
    })
    return () => { disposed = true }
  }, [enter])
  function recordPath(saved: DraftView) {
    const { path_id, draft } = saved
    setSession((active) => {
      if (!active || active.workspace.paths.some((row) => row.path_id === path_id)) return active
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
  if (
    pathname &&
    !["/", "/paths", "/builder", "/characters", "/attempts"].includes(pathname.replace(/\/$/, "") || "/")
  )
    return children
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
        <Context.Provider key={accessGeneration} value={{ ...session, signOut, pending, remember, recordPath, lastCourse, rememberCourse }}>
          <WorkspaceShell pathname={pathname} displayName={session.workspace.display_name} onSignOut={signOut}
            resumeCourseHref={lastCourse ? builderHref(lastCourse.pathId, lastCourse.stepId, lastCourse.lessonId) : "/paths/"}>
            {children}
          </WorkspaceShell>
        </Context.Provider>
      ) : !restoring && (
        <div className="min-h-dvh bg-background">
          <header className="flex min-h-16 flex-wrap items-center gap-3 border-b bg-sidebar px-4 py-2 sm:gap-6 sm:px-6">
            <Image src="/workspace/sponsor.svg" alt="Avelios" width={127} height={21} className="h-auto" data-studio-wordmark />
            <span className="border-l pl-3 text-muted-foreground sm:pl-6">Case Studio</span>
            <StudioThemeToggle className="ml-auto" />
          </header>
          <main className="mx-auto flex min-h-[min(680px,78dvh)] max-w-[520px] items-center px-5">
            <section className="w-full rounded-[24px] border bg-secondary p-7 sm:p-9" data-studio-enter>
              <h1 className="text-[32px] leading-tight font-medium">Educator sign in</h1>
              <p className="mt-3 text-muted-foreground">
                Enter your team-issued credential to open your Case Studio workspace.
              </p>
              <form
                className="mt-7 grid gap-3"
                onSubmit={(e) => {
                  e.preventDefault()
                  if (!busy) void enter(credential)
                }}
              >
                <Label htmlFor="educator-credential">Educator credential</Label>
                <Input
                  id="educator-credential"
                  type="password"
                  autoComplete="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  required
                  value={credential}
                  onChange={(e) => setCredential(e.target.value)}
                />
                {error && (
                  <p role="alert" className="text-sm text-destructive">
                    {error}
                  </p>
                )}
                <Button disabled={busy || !credential.trim()} type="submit" className="mt-2">
                  {busy ? "Opening workspace…" : "Open workspace"}
                </Button>
              </form>
            </section>
          </main>
        </div>
      )}
    </StudioNotifications>
  )
}
