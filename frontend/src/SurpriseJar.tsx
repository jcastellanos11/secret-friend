import { ShareJar } from "./ShareJar";
import { jarHeight, jarImage, jarSlots, jarWidth } from "./jarArtwork";
import { useEffect, useRef, useState } from "react";
import i18next from "i18next";
import type { DailyNote } from "./api";
import { gifts } from "./gifts";
import { Report, type Action } from "./Safety";

const t = (key: string) => i18next.t(key);
const icon = (note: DailyNote) => gifts[note.sweet ?? "letter"];

function Letter({note, close, action}: {note: DailyNote; close: () => void; action: Action}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className="letter" aria-labelledby="letter-title" onClose={close}>
    <form method="dialog" className="absolute right-3 top-3">
      <button aria-label={t("close")} className="text-lg">×</button>
    </form>
    <div className="text-center">
      <span className="text-5xl" role="img" aria-label={t(note.sweet ?? "letter")}>{icon(note)}</span>
      <h2 id="letter-title" className="mt-3">{t("note")} · {t("day")} {note.day}</h2>
    </div>
    <p className="my-5 whitespace-pre-wrap font-serif text-xl leading-relaxed">{note.body}</p>
    <Report kind="note" target={String(note.day)} withinDialog action={async (path, body, indicator) => {
      await action(path, body, indicator);
      dialog.current?.close();
    }} />
  </dialog>;
}

export function SurpriseJar({notes, roomId, memberId, profile, action}: {
  notes: DailyNote[]; roomId: string; memberId: string; profile?: {nickname: string; avatar: string}; action: Action;
}) {
  const countByDay = new Map<number, number>();
  const ordered = [...notes].sort((a, b) => a.day - b.day).map(note => {
    const occurrence = countByDay.get(note.day) ?? 0;
    countByDay.set(note.day, occurrence + 1);
    // Keep the original read-status key for the first note on each day.
    return {...note, key: occurrence ? `${note.day}:${occurrence}` : String(note.day)};
  });
  const prefix = `jar:${roomId}:${memberId}:`;
  const [opened, setOpened] = useState(() => {
    const read = new Set<string>();
    try {
      for (const {key} of ordered) {
        if (localStorage.getItem(prefix + key)) read.add(key);
      }
    } catch { /* Storage may be disabled. */ }
    return read;
  });
  const [customizing, setCustomizing] = useState(false);
  const [selected, setSelected] = useState<string>();
  const letter = ordered.find(n => n.key === selected);
  function open(key: string) {
    setSelected(key);
    setOpened(current => new Set(current).add(key));
    try { localStorage.setItem(prefix + key, "1"); } catch { /* Keep in memory. */ }
  }
  const status = (key: string) => t(opened.has(key) ? "opened" : "unopened");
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
      <small>{ordered.length ? t("jarHelp") : t("noNotes")}</small>
      <div className="jar-frame">
        <div className="jar">
          <img src={jarImage} alt="" width={jarWidth} height={jarHeight} />
          {ordered.slice(0, jarSlots.length).map((note, i) => <button key={note.key} className="jar-gift"
            data-new={!opened.has(note.key)} aria-haspopup="dialog"
            aria-label={`${t("day")} ${note.day}, ${t(note.sweet ?? "letter")}, ${status(note.key)}`}
            style={{left: jarSlots[i][0] + "%", top: jarSlots[i][1] + "%"}}
            onClick={() => open(note.key)}><span>{icon(note)}</span></button>)}
        </div>
      </div>
    </section>
    {ordered.length > 0 && <details>
      <summary>{t("noteHistory")} · {ordered.length}</summary>
      <ol className="mt-2">{ordered.map(note => <li key={note.key} className="py-1">
        <button className="flex w-full items-center gap-3 text-left" aria-haspopup="dialog"
          onClick={() => open(note.key)}>
          <span aria-hidden="true" className="text-2xl">{icon(note)}</span>
          {t("day")} {note.day} · {t(note.sweet ?? "letter")}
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
