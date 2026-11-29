"use client"

import { useEffect, useRef, useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { useModalDismiss } from "@/components/ui/dialog"
import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"

type EditorProps = {
  title: string
  saveLabel: string
  dirty: boolean
  busy: boolean
  saveDisabled?: boolean
  context?: ReactNode
  children: ReactNode
  onCancel: () => void
  onSave: () => void
  returnFocus?: HTMLElement | null
}
export function EditorSheet({
  title,
  saveLabel,
  dirty,
  busy,
  saveDisabled,
  context,
  children,
  onCancel,
  onSave,
  returnFocus,
}: EditorProps) {
  const [discard, setDiscard] = useState(false)
  const returnToEditor = useRef<HTMLElement | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const modal = useModalDismiss(onCancel, returnFocus)
  useEffect(() => {
    if (!dirty) return
    function guard(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener("beforeunload", guard)
    const navigation = (window as Window & { navigation?: EventTarget }).navigation
    function navigate(event: Event) {
      // Let beforeunload handle reload so the editor location can be restored.
      if (!event.cancelable || ("navigationType" in event && event.navigationType === "reload")) return
      if (!window.confirm("Discard your unsaved changes and leave this editor?")) {
        event.preventDefault()
        return
      }
      stopGuarding()
      onCancel()
    }
    function stopGuarding() {
      window.removeEventListener("beforeunload", guard)
      navigation?.removeEventListener("navigate", navigate)
    }
    navigation?.addEventListener("navigate", navigate)
    return stopGuarding
  }, [dirty, onCancel])
  function close() {
    if (busy) return
    if (dirty) {
      returnToEditor.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
      setDiscard(true)
    } else modal.dismiss()
  }
  return (
    <Sheet
      open={modal.open}
      onOpenChange={(open) => {
        if (!open) close()
      }}
    >
      <SheetContent
        closeButtonDisabled={busy}
        onCloseAutoFocus={modal.onCloseAutoFocus}
        onOpenAutoFocus={event => {
          if (!window.matchMedia("(max-width: 710px) and (pointer: coarse)").matches) return
          event.preventDefault()
          heading.current?.focus({ preventScroll: true })
        }}
      >
        <SheetHeader>
          <SheetTitle ref={heading} tabIndex={-1}>{title}</SheetTitle>
          <SheetDescription className="sr-only">Edit the fields and save your changes.</SheetDescription>
        </SheetHeader>
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(e) => {
            e.preventDefault()
            if (!busy && !saveDisabled) onSave()
          }}
        >
          <SheetBody>{context}{children}</SheetBody>
          <SheetFooter>
            <Button type="button" variant="outline" onClick={close} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy || saveDisabled}>
              {busy ? "Saving…" : saveLabel}
            </Button>
          </SheetFooter>
        </form>
        <AlertDialog open={discard} onOpenChange={setDiscard}>
          <AlertDialogContent onCloseAutoFocus={event => {
            if (!modal.open || !returnToEditor.current?.isConnected) return
            event.preventDefault()
            returnToEditor.current.focus({ preventScroll: true })
          }}>
            <AlertDialogHeader>
              <AlertDialogTitle>Discard changes?</AlertDialogTitle>
              <AlertDialogDescription>Your edits have not been saved.</AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Keep editing</AlertDialogCancel>
              <AlertDialogAction onClick={modal.dismiss}>Discard changes</AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </SheetContent>
    </Sheet>
  )
}
