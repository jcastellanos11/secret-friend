import { useEffect, useId, useRef, useState } from "react";
import i18next from "i18next";
import { request } from "./api";
import type { View } from "./Game";

const events = {
  note_received: ["💌", "notes"],
  mission_assigned: ["🎯", "missions"],
  mission_completed: ["📷", "assigned"],
  mission_rated: ["⭐", "missions"],
  mission_auto_rated: ["⭐", "missions"],
  mission_rejected: ["↩", "assigned"],
  final_reveal: ["🏆", "results"],
} as const satisfies Record<string, readonly [string, View]>;

type Item = {
  id: string;
  kind: keyof typeof events;
  room_id: string;
  timezone: string;
  created_at: string;
  read_at: string | null;
};
type Inbox = {unread: number; items: Item[]};
const t = (key: string) => i18next.t(key);

export function Notifications({token, navigate}: {token: string; navigate: (roomId: string, view: View) => void}) {
  const [inbox, setInbox] = useState<Inbox>();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState(false);
  const [saving, setSaving] = useState(false);
  const [revision, setRevision] = useState(0);
  const panelId = useId();
  const anchor = useRef<HTMLDivElement>(null);
  const bell = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    let disposed = false;
    let pending = false;
    let sequence = 0;
    let interval: number | undefined;
    async function refresh(immediate = false) {
      if (document.hidden || (pending && !immediate)) return;
      const ticket = ++sequence;
      pending = true;
      try {
        const next = await request<Inbox>("notifications", undefined, token);
        if (!disposed && ticket === sequence) {
          setInbox(next);
          setError(false);
        }
      } catch {
        if (!disposed && ticket === sequence) setError(true);
      } finally {
        if (ticket === sequence) pending = false;
      }
    }
    function updatePolling() {
      window.clearInterval(interval);
      if (document.hidden) return;
      void refresh(true);
      interval = window.setInterval(() => void refresh(), 30_000);
    }
    updatePolling();
    document.addEventListener("visibilitychange", updatePolling);
    return () => {
      disposed = true;
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", updatePolling);
    };
  }, [token, revision]);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (event.target instanceof Node && !anchor.current?.contains(event.target)) setOpen(false);
    };
    const dismiss = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      setOpen(false);
      if (anchor.current?.contains(document.activeElement)) bell.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", dismiss);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", dismiss);
    };
  }, [open]);

  async function read(item?: Item, follow = false) {
    setSaving(true);
    try {
      if (!item?.read_at) {
        await request(item ? `notifications/${item.id}/read` : "notifications/read-all", {}, token);
        setRevision(current => current + 1);
      }
      if (item && follow) {
        setOpen(false);
        navigate(item.room_id, events[item.kind][1]);
      }
    } catch {
      setError(true);
    } finally {
      setSaving(false);
    }
  }

  const unread = inbox?.unread ?? 0;
  return <div className="notification-anchor" ref={anchor}>
    <button className="notification-bell" ref={bell} type="button"
      aria-label={`${t("notifications")} · ${i18next.t("notificationUnread", {count: unread})}`}
      aria-expanded={open} aria-controls={panelId}
      onClick={() => {
        setOpen(current => !current);
        if (!open) setRevision(current => current + 1);
      }}>
      <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0" />
      </svg>
      {unread > 0 && <span className="notification-badge" aria-hidden="true">{unread > 99 ? "99+" : unread}</span>}
    </button>
    <section className="notification-panel" id={panelId} hidden={!open}>
      <div className="notification-heading">
        <h2>{t("notifications")}</h2>
        <button type="button" disabled={saving || !unread} onClick={() => void read()}>{t("notificationReadAll")}</button>
      </div>
      {error && <p role="status">{t("notificationError")}</p>}
      {!error && !inbox && <small>{t("notificationLoading")}</small>}
      {inbox?.items.length === 0 && <small>{t("notificationEmpty")}</small>}
      <ul>
        {inbox?.items.map(item => {
          const [icon] = events[item.kind];
          return <li key={item.id} className="notification-item" data-unread={!item.read_at}>
            <button className="notification-link" type="button" disabled={saving} onClick={() => void read(item, true)}>
              <span aria-hidden="true">{icon}</span>
              <span>
                <strong>{t("notification_" + item.kind)}</strong>
                <small><time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString(
                  i18next.language, {dateStyle: "short", timeStyle: "short", timeZone: item.timezone},
                )}</time> · {t(item.read_at ? "notificationRead" : "notificationNew")}</small>
              </span>
            </button>
            {!item.read_at && <button className="plain" type="button" disabled={saving}
              onClick={() => void read(item)}>{t("notificationMarkRead")}</button>}
          </li>;
        })}
      </ul>
    </section>
  </div>;
}
