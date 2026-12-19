import { useEffect, useRef, useState } from "react";
import i18next from "i18next";
import type { DailyNote } from "./api";
import { gifts } from "./gifts";
import { Report, type Action } from "./Safety";

const t = (key: string) => i18next.t(key);
// Percentage centers in the original artwork, leaving the tag clear.
const slots = [
  [49, 83], [36, 83], [62, 83],
  [43, 71], [56, 71], [30, 71], [69, 71],
  [42, 59], [55, 59], [68, 59], [29, 59],
  [42, 47], [30, 47], [54, 47],
];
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
    <Report kind="note" target={String(note.day)} action={(path, body) => {
      dialog.current?.close();
      action(path, body);
    }} />
  </dialog>;
}

export function SurpriseJar({notes, roomId, memberId, action}: {
  notes: DailyNote[]; roomId: string; memberId: string; action: Action;
}) {
  const ordered = [...notes].sort((a, b) => a.day - b.day);
  const prefix = `jar:${roomId}:${memberId}:`;
  const [opened, setOpened] = useState(() => {
    const days = new Set<number>();
    try {
      for (let day = 1; day <= slots.length; day++) {
        if (localStorage.getItem(prefix + day)) days.add(day);
      }
    } catch { /* Storage may be disabled. */ }
    return days;
  });
  const [selected, setSelected] = useState<number>();
  const letter = ordered.find(n => n.day === selected);
  function open(day: number) {
    setSelected(day);
    setOpened(new Set(opened).add(day));
    try { localStorage.setItem(prefix + day, "1"); } catch { /* Keep in memory. */ }
  }
  const status = (day: number) => t(opened.has(day) ? "opened" : "unopened");
  return <>
    <section className="jar-panel text-center">
      <h2>{t("jar")}</h2>
      <small>{ordered.length ? t("jarHelp") : t("noNotes")}</small>
      <div className="jar-frame">
        <div className="jar">
          <img src="/assets/jar/empty-jar.png" alt="" width="1261" height="1247" />
          {ordered.map((note, i) => <button key={note.day} className="jar-gift"
            data-new={!opened.has(note.day)} aria-haspopup="dialog"
            aria-label={`${t("day")} ${note.day}, ${t(note.sweet ?? "letter")}, ${status(note.day)}`}
            style={{left: slots[i][0] + "%", top: slots[i][1] + "%"}}
            onClick={() => open(note.day)}><span>{icon(note)}</span></button>)}
        </div>
      </div>
    </section>
    {ordered.length > 0 && <details>
      <summary>{t("noteHistory")} · {ordered.length}</summary>
      <ol className="mt-2">{ordered.map(note => <li key={note.day} className="py-1">
        <button className="flex w-full items-center gap-3 text-left" aria-haspopup="dialog"
          onClick={() => open(note.day)}>
          <span aria-hidden="true" className="text-2xl">{icon(note)}</span>
          {t("day")} {note.day} · {t(note.sweet ?? "letter")}
          <small className="ml-auto">{status(note.day)}</small>
        </button>
      </li>)}</ol>
    </details>}
    {letter && <Letter note={letter} close={() => setSelected(undefined)} action={action} />}
  </>;
}
