import * as Dialog from "@radix-ui/react-dialog";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { portraitKeys } from "./api";

export function Button({
  tone = "outline",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  tone?: "primary" | "outline" | "ghost";
}) {
  return (
    <button
      type="button"
      {...props}
      className={"button " + tone + " " + className}
    />
  );
}
export function Modal({
  title,
  detail,
  children,
  close,
  busy = false,
  wide = false,
}: {
  title: string;
  detail?: string;
  children: ReactNode;
  close: () => void;
  busy?: boolean;
  wide?: boolean;
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(v) => {
        if (!v && !busy) close();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content
          className={
            "modal " +
            (wide
              ? "wide"
              : title === "Publish this path?"
                ? "confirm"
                : "drawer")
          }
          aria-describedby={detail ? "dialog-description" : undefined}
          onCloseAutoFocus={(e) => {
            e.preventDefault();
            document
              .querySelector<HTMLElement>('[data-opener="true"]')
              ?.focus();
          }}
        >
          <div className="modal-heading">
            <Dialog.Title>{title}</Dialog.Title>
            <Button
              tone="ghost"
              aria-label="Close dialog"
              disabled={busy}
              onClick={close}
            >
              {wide ? "Done" : "×"}
            </Button>
          </div>
          {detail && (
            <Dialog.Description id="dialog-description">
              {detail}
            </Dialog.Description>
          )}
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function Avatar({ name, portrait }: { name: string; portrait: string }) {
  return portraitKeys.includes(portrait) ? (
    <img className="avatar" src={"/" + portrait + ".png"} alt="" />
  ) : (
    <span className="avatar initials" aria-hidden="true">
      {name.slice(0, 1)}
    </span>
  );
}
export function ErrorLine({ message }: { message: string }) {
  return message ? (
    <p role="alert" className="error">
      {message}
    </p>
  ) : null;
}
