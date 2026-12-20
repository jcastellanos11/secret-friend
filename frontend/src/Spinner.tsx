import { createContext, useContext, useEffect, useState, type ComponentProps } from "react";
import i18next from "i18next";

export const PendingAction = createContext<string | null>(null);

export function Spinner({large = false}: {large?: boolean}) {
  return <span className={large ? "spinner spinner-large" : "spinner"} aria-hidden="true" />;
}

export function useSlowRequest(pending: string | boolean | null) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    setSlow(false);
    if (!pending) return;
    const timer = window.setTimeout(() => setSlow(true), 5000);
    return () => window.clearTimeout(timer);
  }, [pending]);
  return Boolean(pending) && slow;
}

export function LoadingStatus({slow = false, centered = false, label}: {
  slow?: boolean; centered?: boolean; label?: string;
}) {
  return <div className={`loading-status${centered ? " loading-centered" : ""}${slow ? " loading-slow" : ""}`} role="status">
    <Spinner large={centered} />
    <span>{slow ? i18next.t("loadingSlow") : label ?? i18next.t("loading")}</span>
  </div>;
}

export function LoadingButton({actionKey, pending, children, disabled, ...props}: ComponentProps<"button"> & {
  actionKey?: string; pending?: boolean;
}) {
  const currentAction = useContext(PendingAction);
  const loading = pending ?? (actionKey !== undefined && currentAction === actionKey);
  return <button {...props} disabled={disabled || loading} aria-busy={loading || undefined}>
    {loading && <Spinner />}
    {children}
  </button>;
}
