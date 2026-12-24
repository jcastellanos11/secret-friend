import { ShareJar } from "./ShareJar";
import { jarHeight, jarImage, jarSlots, jarWidth } from "./jarArtwork";
import { useEffect, useRef, useState } from "react";
import i18next from "i18next";
import { request, restoreSession, type DailyNote, type ReceivedGift, type ReceivedNotePage } from "./api";
import { LoadingStatus, useSlowRequest } from "./Spinner";
import { gifts } from "./gifts";
import { Report, type Action } from "./Safety";

const t = (key: string) => i18next.t(key);
const icon = (note: DailyNote) => gifts[note.sweet ?? "letter"];
const label = (note: JarNote) => [note.finalId && t("final_note"), t(note.sweet ?? "letter")].filter(Boolean).join(" · ");

type JarNote = DailyNote & {key: string; finalId?: string};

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

export function SurpriseJar({notes, roomId, memberId, profile, hasFinale, revision, action}: {
  notes: DailyNote[]; roomId: string; memberId: string; profile?: {nickname: string; avatar: string};
  hasFinale: boolean; revision: number; action: Action;
}) {
  const ordinary = [...notes].sort((a, b) => a.day - b.day);
  const prefix = `jar:${roomId}:${memberId}:`;
  const [opened, setOpened] = useState<Set<string>>(() => new Set());
  const [customizing, setCustomizing] = useState<{roomId?: string; collection: ReceivedGift[]}>();
  const [selected, setSelected] = useState<string>();
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{requested: number; data?: ReceivedNotePage}>();
  const current = result?.requested === page ? result : undefined;
  const loading = hasFinale && !current;
  const slow = useSlowRequest(loading);
  useEffect(() => {
    if (!hasFinale) return;
    const controller = new AbortController();
    request<ReceivedNotePage>(`received-notes?page=${page}`, undefined, restoreSession(), roomId, controller.signal)
      .then(data => { if (!controller.signal.aborted) setResult({requested: page, data}); },
        () => { if (!controller.signal.aborted) setResult({requested: page}); });
    return () => controller.abort();
  }, [hasFinale, page, revision, retry, roomId]);
  const loaded = current?.data;
  const visible: JarNote[] = hasFinale
    ? (loaded?.notes ?? []).slice().reverse().map(({final_id, ...note}) => ({
        ...note, key: final_id ? `final:${final_id}` : String(note.day), finalId: final_id ?? undefined,
      }))
    : ordinary.map(note => ({...note, key: String(note.day)}));
  const count = hasFinale ? result?.data?.count ?? 0 : ordinary.length;
  const pages = result?.data?.pages ?? 1;
  const displayedPage = loaded?.page ?? page;
  const letter = visible.find(note => note.key === selected);

  function customize() {
    if (!hasFinale) {
      setCustomizing({collection: ordinary.map(({day, sweet}) => ({day, sweet, final_id: null}))});
    } else if (loaded && loaded.notes.length === loaded.count) {
      setCustomizing({collection: loaded.notes.map(({day, sweet, final_id}) => ({day, sweet, final_id})).reverse()});
    } else {
      setCustomizing({roomId, collection: []});
    }
  }

  function isRead(key: string) {
    try { return opened.has(key) || Boolean(localStorage.getItem(prefix + key)); }
    catch { return opened.has(key); }
  }
  function turn(change: number) {
    setSelected(undefined);
    setPage(displayedPage + change);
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
          title={t("shareJar")} aria-haspopup="dialog" disabled={loading} onClick={customize}>
          <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 16V3m-4 4 4-4 4 4M6 11H4v10h16V11h-2" />
          </svg>
        </button>}
      </div>
      {!loading && (!hasFinale || loaded) && <small>{count ? t("jarHelp") : t("noNotes")}</small>}
      {(pages > 1 || displayedPage > 1) && <div className="jar-pages">
        <button type="button" disabled={loading || displayedPage === 1} onClick={() => turn(-1)}>{t("jarNewer")}</button>
        <span aria-live="polite">{i18next.t("jarPage", {page: displayedPage, pages, total: count})}</span>
        <button type="button" disabled={loading || displayedPage >= pages} onClick={() => turn(1)}>{t("jarOlder")}</button>
      </div>}
      {loading && <LoadingStatus slow={slow} />}
      {current && !loaded && <button type="button" onClick={() => {
        setResult(undefined);
        setRetry(value => value + 1);
      }}>{t("tryAgain")}</button>}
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
    </section>
    <details hidden={!visible.length}>
      <summary>{t("noteHistory")} · {count}</summary>
      <ol className="mt-2">{visible.map(note => <li key={note.key} className="py-1">
        <button className="flex w-full items-center gap-3 text-left" aria-haspopup="dialog"
          onClick={() => open(note.key)}>
          <span aria-hidden="true" data-finale={Boolean(note.finalId)} className="jar-history-gift text-2xl">{icon(note)}</span>
          {t("day")} {note.day} · {label(note)}
          <small className="ml-auto">{status(note.key)}</small>
        </button>
      </li>)}</ol>
    </details>
    {customizing && profile && <ShareJar profile={profile} {...customizing}
      close={() => setCustomizing(undefined)} />}
    {letter && <Letter note={letter} close={() => setSelected(undefined)} action={action} />}
  </>;
}
