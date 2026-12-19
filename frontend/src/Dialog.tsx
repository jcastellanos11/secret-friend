import { useEffect, useId, useRef, type ReactNode } from "react";
import i18next from "i18next";

export function Dialog({title, close, children, wide = false, className = "", titleAction}: {title: string; close: () => void; children: ReactNode; wide?: boolean; className?: string; titleAction?: ReactNode}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => { ref.current?.showModal(); }, []);
  return <dialog ref={ref} className={`letter ${wide ? "photo-dialog" : ""} ${className}`} aria-labelledby={titleId} onClose={close}>
    <form method="dialog" className="absolute right-3 top-3">
      <button aria-label={i18next.t("close")}>×</button>
    </form>
    <div className="relative flex items-center gap-2 pr-12 mb-3">
      <h2 id={titleId}>{title}</h2>
      {titleAction}
    </div>
    {children}
  </dialog>;
}
