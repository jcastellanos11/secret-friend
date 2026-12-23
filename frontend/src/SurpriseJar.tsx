import { ShareJar } from "./ShareJar";
import { jarHeight, jarImage, jarSlots, jarWidth } from "./jarArtwork";
import { useEffect, useRef, useState } from "react";
import i18next from "i18next";
import { request, restoreSession, type DailyNote, type FinalNote } from "./api";
import { LoadingStatus, useSlowRequest } from "./Spinner";
import { gifts } from "./gifts";
import { Report, type Action } from "./Safety";

const t = (key: string) => i18next.t(key);
const icon = (note: DailyNote) => gifts[note.sweet ?? "letter"];
const label = (note: JarNote) => [note.finalId && t("final_note"), t(note.sweet ?? "letter")].filter(Boolean).join(" · ");

type JarNote = DailyNote & {key: string; finalId?: string};
type FinalPage = {notes: FinalNote[]; has_more: boolean};

function Letter({note, close, action}: {note: JarNote; close: () => void; action: Action}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className={note.finalId ? "letter finale-coral" : "letter"} aria-labelledby="letter-title" onClose={close}>
    <form method="dialog" className="absolute right-3 top-3">
      <button aria-label={t("close")} className="text-lg">×</button>
    </form>
    <div className="text-center">
      <span className="text-5xl" role="img" aria-label={t(note.sweet ?? "letter")}>{icon(note)}</span>
      <h2 id="letter-title" className="mt-3">{t("note")} · {t("day")} {note.day}</h2>
      {note.finalId && <small>{t("anonymousParticipant")}</small>}
    </div>
    <p className="my-5 whitespace-pre-wrap font-serif text-xl leading-relaxed">{note.body}</p>
    <Report kind={note.finalId ? "final_note" : "note"} target={note.finalId ?? String(note.day)} action={async (path, body, indicator) => {
      await action(path, body, indicator);
      dialog.current?.close();
    }} />
  </dialog>;
}

export function SurpriseJar({notes, roomId, memberId, profile, finalDay, revision, action}: {
  notes: DailyNote[]; roomId: string; memberId: string; profile?: {nickname: string; avatar: string};
  finalDay?: number; revision: number; action: Action;
}) {
  const countByDay = new Map<number, number>();
  const ordered = [...notes].sort((a, b) => a.day - b.day).map(note => {
    const occurrence = countByDay.get(note.day) ?? 0;
    countByDay.set(note.day, occurrence + 1);
    // Keep the original read-status key for the first note on each day.
    return {...note, key: occurrence ? `${note.day}:${occurrence}` : String(note.day)};
  });
  const prefix = `jar:${roomId}:${memberId}:`;
  const [opened, setOpened] = useState<Set<string>>(() => new Set());
  const [customizing, setCustomizing] = useState(false);
  const [selected, setSelected] = useState<string>();
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const start = page * jarSlots.length;
  const ordinary = ordered.slice(start, start + jarSlots.length);
  const offset = Math.max(0, start - ordered.length);
  const limit = jarSlots.length - ordinary.length;
  const [response, setResponse] = useState<{offset: number; limit: number; data?: FinalPage; failed?: boolean}>();
  const current = response?.offset === offset && response.limit === limit ? response : undefined;
  const loading = Boolean(finalDay && !current && ordered.length <= start + jarSlots.length);
  const slow = useSlowRequest(loading);
  useEffect(() => {
    if (!finalDay || (limit === 0 && ordered.length > start + jarSlots.length)) return;
    const controller = new AbortController();
    request<FinalPage>(`final-notes?offset=${offset}&limit=${limit}`, undefined, restoreSession(), roomId, controller.signal)
      .then(data => { if (!controller.signal.aborted) setResponse({offset, limit, data}); },
        () => { if (!controller.signal.aborted) setResponse({offset, limit, failed: true}); });
    return () => controller.abort();
  }, [finalDay, offset, limit, ordered.length, start, revision, retry, roomId]);
  const visible: JarNote[] = [...ordinary, ...(current?.data?.notes ?? []).map(note => ({
    day: finalDay!, body: note.body, sweet: note.sweet, key: `final:${note.id}`, finalId: note.id,
  }))];
  const next = ordered.length > start + jarSlots.length || current?.data?.has_more;
  const letter = visible.find(note => note.key === selected);

  function isRead(key: string) {
    try { return opened.has(key) || Boolean(localStorage.getItem(prefix + key)); }
    catch { return opened.has(key); }
  }
  function turn(change: number) {
    setSelected(undefined);
    setPage(value => value + change);
  }
  function open(key: string) {
    setSelected(key);
    setOpened(current => new Set(current).add(key));
    try { localStorage.setItem(prefix + key, "1"); } catch { /* Keep in memory. */ }
  }
  const status = (key: string) => t(isRead(key) ? "opened" : "unopened");
  return <>
    <section className="jar-panel text-center">
      <div className="jar-heading">
        <h2>{t("jar")}</h2>
        {profile && <button className="jar-share-button" type="button" aria-label={t("shareJar")}
          title={t("shareJar")} aria-haspopup="dialog" onClick={() => setCustomizing(true)}>
          <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 16V3m-4 4 4-4 4 4M6 11H4v10h16V11h-2" />
          </svg>
        </button>}
      </div>
      <small>{visible.length ? t("jarHelp") : t("noNotes")}</small>
      <div className="jar-frame">
        <div className="jar">
          <img src={jarImage} alt="" width={jarWidth} height={jarHeight} />
          {visible.map((note, i) => <button key={note.key} className="jar-gift"
            data-new={!isRead(note.key)} data-finale={Boolean(note.finalId)} aria-haspopup="dialog"
            aria-label={`${t("day")} ${note.day}, ${label(note)}, ${status(note.key)}`}
            style={{left: jarSlots[i][0] + "%", top: jarSlots[i][1] + "%"}}
            onClick={() => open(note.key)}><span>{icon(note)}</span></button>)}
        </div>
      </div>
      {loading && <LoadingStatus slow={slow} />}
      {current?.failed && <button type="button" onClick={() => {
        setResponse(undefined);
        setRetry(value => value + 1);
      }}>{t("tryAgain")}</button>}
      {(page > 0 || next) && <div className="jar-pages">
        <button type="button" disabled={page === 0} onClick={() => turn(-1)}>{t("jarPrevious")}</button>
        <span aria-live="polite">{page + 1}</span>
        <button type="button" disabled={!next} onClick={() => turn(1)}>{t("jarNext")}</button>
      </div>}
    </section>
    {visible.length > 0 && <details>
      <summary>{t("noteHistory")} · {visible.length}</summary>
      <ol className="mt-2">{visible.map(note => <li key={note.key} className="py-1">
        <button className="flex w-full items-center gap-3 text-left" aria-haspopup="dialog"
          onClick={() => open(note.key)}>
          <span aria-hidden="true" data-finale={Boolean(note.finalId)} className="jar-history-gift text-2xl">{icon(note)}</span>
          {t("day")} {note.day} · {label(note)}
          <small className="ml-auto">{status(note.key)}</small>
        </button>
      </li>)}</ol>
    </details>}
    {customizing && profile && <ShareJar profile={profile}
      items={ordered.map(({key, sweet}) => ({id: key, gift: sweet ?? "letter"}))}
      close={() => setCustomizing(false)} />}
    {letter && <Letter note={letter} close={() => setSelected(undefined)} action={action} />}
  </>;
}
