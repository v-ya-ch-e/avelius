"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useCallback, useEffect, useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { useStudioRead, type StudioApi } from "@/lib/api"
import { CharacterGrid, CharacterSettings, newCharacter } from "@/features/characters"
import { PathsCatalogue, WorkspaceShell, builderHref } from "@/features/workspace"
import type { Assets, Character } from "@/lib/contracts"
import { useStudio } from "./studio-session"

export function WorkspaceEntry() {
  const { workspace } = useStudio()
  const router = useRouter()
  useEffect(() => {
    router.replace(workspace.current_path_id ? builderHref(workspace.current_path_id) : "/paths/")
  }, [router, workspace])
  return (
    <p role="status" className="p-8">
      Opening workspace…
    </p>
  )
}
export function Feedback({
  message,
  retry,
  back = false,
}: {
  message: string
  retry?: () => void
  back?: boolean
}) {
  return (
    <div className="grid justify-items-start gap-4 rounded-xl border bg-secondary p-5">
      <p role={retry || back ? "alert" : "status"}>{message}</p>
      {retry && (
        <Button variant="outline" onClick={retry}>
          Retry
        </Button>
      )}
      {back && (
        <Link className="underline" href="/paths/">
          Return to learning paths
        </Link>
      )}
    </div>
  )
}
export function PathsRoute() {
  const { api, workspace, signOut } = useStudio()
  const paths = useStudioRead(workspace.educator_id, (s) => api.workspace(s))
  return (
    <WorkspaceShell location="paths" displayName={workspace.display_name} onSignOut={signOut}>
      <PathsCatalogue
        paths={paths.data?.paths ?? null}
        error={paths.error?.message}
        onRetry={paths.reload}
      />
    </WorkspaceShell>
  )
}
export function Catalogues({
  api,
  children,
}: {
  api: StudioApi
  children: (characters: Character[], assets: Assets) => ReactNode
}) {
  const { workspace } = useStudio()
  const read = useStudioRead(workspace.educator_id, (s) => Promise.all([api.characters(s), api.assets(s)]))
  if (read.state === "error") return <Feedback message={read.error.message} retry={read.reload} />
  if (read.state !== "ready") return <Feedback message="Loading character catalogue…" />
  return children(read.data[0], read.data[1])
}
export function CharactersRoute() {
  const { api, workspace, signOut } = useStudio()
  const [catalogue, setCatalogue] = useState(0)
  const [focusId, setFocusId] = useState<string>()
  const [add, setAdd] = useState(0)
  const [notice, setNotice] = useState("")
  return (
    <WorkspaceShell
      location="characters"
      displayName={workspace.display_name}
      onSignOut={signOut}
      toolbar={
        <Button
          size="sm"
          onClick={() => {
            setAdd((n) => n + 1)
            setNotice("")
          }}
        >
          ＋ Add character
        </Button>
      }
    >
      <p role="status" className="text-mint">
        {notice}
      </p>
      <Catalogues key={catalogue} api={api}>
        {(characters, assets) => (
          <CharactersScreen
            characters={characters}
            assets={assets}
            add={add}
            focusId={focusId}
            onCloseAdd={() => setAdd(0)}
            onSaved={(id) => {
              setFocusId(id)
              setNotice("Character saved.")
              setAdd(0)
              setCatalogue((n) => n + 1)
            }}
          />
        )}
      </Catalogues>
    </WorkspaceShell>
  )
}
function CharactersScreen({
  characters,
  assets,
  add,
  focusId,
  onCloseAdd,
  onSaved,
}: {
  characters: Character[]
  assets: Assets
  add: number
  focusId?: string
  onCloseAdd: () => void
  onSaved: (id: string) => void
}) {
  const { api, pending, remember } = useStudio()
  const [restore] = useState(() =>
    pending?.kind === "character" && (pending.isNew || characters.some((c) => c.id === pending.initial.id))
      ? pending
      : null,
  )
  const [edit, setEdit] = useState<{
    initial: Character
    isNew: boolean
    focus: HTMLElement | null
    restored?: Character
  } | null>(() =>
    restore
      ? { initial: restore.initial, isNew: restore.isNew, focus: null, restored: restore.value }
      : null,
  )
  const [seenAdd, setSeenAdd] = useState(0)
  if (add !== seenAdd) {
    setSeenAdd(add)
    if (add)
      setEdit({ initial: newCharacter(assets), isNew: true, focus: document.activeElement as HTMLElement })
  }
  const isNew = edit?.isNew ?? false
  const record = useCallback(
    (initial: Character, value: Character | null) =>
      remember(value ? { kind: "character", isNew, initial, value } : null),
    [remember, isNew],
  )
  return (
    <>
      <CharacterGrid
        focusId={focusId}
        characters={characters}
        assets={assets}
        onEdit={(initial) =>
          setEdit({ initial, isNew: false, focus: document.activeElement as HTMLElement })
        }
      />
      {edit && (
        <CharacterSettings
          key={edit.initial.id}
          initial={edit.initial}
          isNew={edit.isNew}
          assets={assets}
          returnFocus={edit.focus}
          restored={edit.restored}
          onPending={record}
          onCancel={() => {
            remember(null)
            setEdit(null)
            onCloseAdd()
          }}
          readCurrent={(id) => api.character(id)}
          onSave={async (c, create) => {
            await api.saveCharacter(c, create)
            remember(null)
            onSaved(c.id)
          }}
        />
      )}
    </>
  )
}
