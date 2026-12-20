import { useEffect, useId, useRef, type ReactNode, type RefObject } from "react";
import i18next from "i18next";

export function Dialog({title, close, children, wide = false, className = "", titleAction, describedBy, focusOnOpen, busy = false}: {title: string; close: () => void; children: ReactNode; wide?: boolean; className?: string; titleAction?: ReactNode; describedBy?: string; focusOnOpen?: RefObject<HTMLElement | null>; busy?: boolean}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const previous = document.activeElement;
    const dialog = ref.current;
    dialog?.showModal();
    focusOnOpen?.current?.focus();
    return () => {
      dialog?.close();
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, [focusOnOpen]);
  return <dialog ref={ref} className={`letter ${wide ? "photo-dialog" : ""} ${className}`} aria-labelledby={titleId} aria-describedby={describedBy}
    onCancel={event => { if (busy) event.preventDefault(); }} onClose={close}>
    <form method="dialog" className="absolute right-3 top-3">
      <button disabled={busy} aria-label={i18next.t("close")}>×</button>
    </form>
    <div className="relative flex items-center gap-2 pr-12 mb-3">
      <h2 id={titleId}>{title}</h2>
      {titleAction}
    </div>
    {children}
  </dialog>;
}
