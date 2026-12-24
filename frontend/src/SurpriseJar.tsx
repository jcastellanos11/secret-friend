import { ShareJar } from "./ShareJar";
import { jarHeight, jarImage, jarWidth, layoutJarGifts } from "./jarArtwork";
import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import i18next from "i18next";
import { loadJarNotes, request, restoreSession, type DailyNote, type ReceivedGift, type ReceivedNote, type ReceivedNotePage } from "./api";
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
      if (dialog.current?.open) dialog.current.close();
      else close();
    }} />
  </dialog>;
}

export function SurpriseJar({notes, roomId, memberId, profile, hasFinale, revision, action}: {
  notes: DailyNote[]; roomId: string; memberId: string; profile?: {nickname: string; avatar: string};
  hasFinale: boolean; revision: number; action: Action;
}) {
  const prefix = `jar:${roomId}:${memberId}:`;
  const [opened, setOpened] = useState<Set<string>>(() => new Set());
  const [historyOpen, setHistoryOpen] = useState(false);
  const [customizing, setCustomizing] = useState<ReceivedGift[]>();
  const [selected, setSelected] = useState<string>();
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{revision: number; notes?: ReceivedNote[]}>();
  const current = result?.revision === revision ? result : undefined;
  const loading = hasFinale && !current;
  const slow = useSlowRequest(loading);
  useEffect(() => {
    if (!hasFinale) return;
    const controller = new AbortController();
    const token = restoreSession();
    loadJarNotes(page => request<ReceivedNotePage>(`received-notes?page=${page}`, undefined, token, roomId, controller.signal))
      .then(notes => {
        if (!controller.signal.aborted) setResult({revision, notes});
      }, () => {
        if (!controller.signal.aborted) setResult({revision});
        controller.abort();
      });
    return () => controller.abort();
  }, [hasFinale, revision, retry, roomId]);
  const loaded = current?.notes;
  const visible = useMemo<JarNote[]>(() => hasFinale
    ? (loaded ?? []).map(({final_id, ...note}) => ({
        ...note, key: final_id ? `final:${final_id}` : String(note.day), finalId: final_id ?? undefined,
      }))
    : [...notes].sort((a, b) => a.day - b.day).map(note => ({...note, key: String(note.day)})),
  [hasFinale, loaded, notes]);
  const count = visible.length;
  const layout = useMemo(() => layoutJarGifts(count, 100, 100 * jarHeight / jarWidth), [count]);
  // A representative subset moves in very full jars, keeping the animation budget bounded.
  const motionStride = Math.ceil(count / 36);
  const letter = visible.find(note => note.key === selected);
  const storedReads = useMemo(() => {
    const read = new Set<string>();
    try {
      for (const note of visible) if (localStorage.getItem(prefix + note.key)) read.add(note.key);
    } catch { /* Keep in-memory status when storage is unavailable. */ }
    return read;
  }, [prefix, visible]);

  function isRead(key: string) {
    return opened.has(key) || storedReads.has(key);
  }
  function customize() {
    setCustomizing(visible.map(({day, sweet, finalId}) => ({day, sweet, final_id: finalId ?? null})));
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
          title={t("shareJar")} aria-haspopup="dialog" disabled={hasFinale && !loaded} onClick={customize}>
          <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 16V3m-4 4 4-4 4 4M6 11H4v10h16V11h-2" />
          </svg>
        </button>}
      </div>
      {(!hasFinale || loaded) && <>
        <strong className="jar-count">{i18next.t("shareSurprises", {count})}</strong>
        <small>{count ? t("jarHelp") : t("noNotes")}</small>
      </>}
      {loading && <LoadingStatus slow={slow} />}
      {current && !loaded && <button type="button" onClick={() => {
        setResult(undefined);
        setRetry(value => value + 1);
      }}>{t("tryAgain")}</button>}
      <div className="jar-frame">
        <div className="jar" data-reading={Boolean(letter || customizing)} style={{
          "--gift-cell": layout.cell + "%",
          "--gift-size": layout.size + "cqw",
          "--gift-travel": layout.cell * .12 + "cqw",
        } as CSSProperties}>
          <img src={jarImage} alt="" width={jarWidth} height={jarHeight} />
          {visible.map((note, i) => <button key={note.key} className="jar-gift"
            data-new={!isRead(note.key)} data-finale={Boolean(note.finalId)}
            data-float={i % motionStride === 0} aria-haspopup="dialog"
            aria-label={`${i + 1}. ${t("day")} ${note.day}, ${label(note)}, ${status(note.key)}`}
            style={{left: layout.positions[i][0] + "%", top: layout.positions[i][1] * jarWidth / jarHeight + "%"}}
            onClick={() => open(note.key)}><span>{icon(note)}</span></button>)}
        </div>
      </div>
    </section>
    <details hidden={!visible.length} onToggle={event => setHistoryOpen(event.currentTarget.open)}>
      <summary>{t("noteHistory")} · {count}</summary>
      {historyOpen && <ol className="jar-history mt-2">{visible.map(note => <li key={note.key} className="py-1">
        <button className="flex w-full items-center gap-3 text-left" aria-haspopup="dialog"
          onClick={() => open(note.key)}>
          <span aria-hidden="true" data-finale={Boolean(note.finalId)} className="jar-history-gift text-2xl">{icon(note)}</span>
          {t("day")} {note.day} · {label(note)}
          <small className="ml-auto">{status(note.key)}</small>
        </button>
      </li>)}</ol>}
    </details>
    {customizing && profile && <ShareJar profile={profile} collection={customizing}
      close={() => setCustomizing(undefined)} />}
    {letter && <Letter note={letter} close={() => setSelected(undefined)} action={action} />}
  </>;
}
