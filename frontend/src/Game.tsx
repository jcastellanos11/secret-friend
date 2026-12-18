import { useEffect, useState } from "react";
import i18next from "i18next";
import { restoreSession, type Dashboard, type Mission, type Play, type Settings, type Sweet } from "./api";

const t = (key: string) => i18next.t(key);
const sweets: Record<Sweet, string> = {donut: "🍩", candy: "🍬", chocolate: "🍫", coffee: "☕"};
type Action = (path: string, body?: object) => void;
const text = (prompt: Mission["prompt"]) => prompt.custom ?? prompt[i18next.language] ?? prompt.en;

function NoteForm({ day, action }: {day: number; action: Action}) {
  return <form className="panel" onSubmit={e => {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    action("notes", {day, body: fields.get("body"), sweet: fields.get("sweet") || null});
  }}>
    <label>{t("note")}<textarea name="body" required maxLength={500} rows={3} /></label>
    <small>{t("anonymous")}</small>
    <fieldset>
      <legend>{t("sweet")}</legend>
      <div className="grid grid-cols-5 gap-1">
        {["", ...Object.keys(sweets)].map(key => <label className="avatar" key={key}>
          <input className="sr-only" type="radio" name="sweet" value={key}
            defaultChecked={!key} aria-label={t(key || "none")} />
          <span title={t(key || "none")}>{sweets[key as Sweet] || "−"}</span>
        </label>)}
      </div>
    </fieldset>
    <button className="primary">{t("sendNote")}</button>
  </form>;
}

function OfferForm({ play, action }: {play: Play; action: Action}) {
  const [choice, setChoice] = useState(play.suggestion ?? Object.keys(play.choices)[0]);
  const [custom, setCustom] = useState(false);
  return <form className="panel" onSubmit={e => {
    e.preventDefault();
    const payload = custom ? {custom: new FormData(e.currentTarget).get("custom")} : {catalog_id: choice};
    action("missions", {day: play.day, attempt: play.next_attempt, ...payload});
  }}>
    <h2>{t("newMission")}</h2>
    <div className="flex flex-wrap gap-2">
      <button type="button" aria-pressed={!custom} onClick={() => setCustom(false)}>{t("choose")}</button>
      <button type="button" onClick={() => {
        setCustom(false);
        const ids = Object.keys(play.choices).filter(id => id !== choice);
        setChoice(ids[Math.floor(Math.random() * ids.length)] ?? play.suggestion!);
      }}>{t("random")}</button>
      <button type="button" aria-pressed={custom} onClick={() => setCustom(true)}>{t("custom")}</button>
    </div>
    {custom ? <textarea name="custom" required maxLength={300} aria-label={t("custom")} /> : <>
      <select value={choice} aria-label={t("choose")} onChange={e => setChoice(e.target.value)}>
        {Object.entries(play.choices).map(([id, prompt]) =>
          <option value={id} key={id}>{text(prompt)}</option>)}
      </select>
      <p>{text(play.choices[choice])}</p>
    </>}
    <button className="primary">{t("sendMission")}</button>
  </form>;
}

function Photo({ id, roomId, auto }: {id: string; roomId: string; auto: boolean}) {
  const [show, setShow] = useState(auto);
  const [url, setUrl] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!show) return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    async function load() {
      const response = await fetch("/api/evidence/" + id, {
        headers: {Authorization: "Bearer " + restoreSession(), "X-Room-Id": roomId},
        cache: "no-store", signal: controller.signal,
      });
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (!controller.signal.aborted) {
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      }
    }
    load().catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id, roomId, show]);
  if (failed) return <p role="alert">{t("not_found")}</p>;
  if (!show) return <button onClick={() => setShow(true)}>{t("showPhoto")}</button>;
  return url && <img className="max-h-96 rounded-xl object-contain" src={url} alt={t("photo")} />;
}

function MissionCard({ m, sent, roomId, action }: {
  m: Mission; sent: boolean; roomId: string; action: Action;
}) {
  const {id, status} = m;
  const respond = (decision: string) => action("decision", {id, decision});
  return <article className="panel">
    <small>{t("day")} {m.day} · {t(status)} {m.rating && "★ " + m.rating + "/5"}</small>
    {status !== "protected" && <strong className="whitespace-pre-wrap">{text(m.prompt)}</strong>}
    {!sent && status === "offered" &&
      <button className="primary" onClick={() => respond("accept")}>{t("take")}</button>}
    {!sent && status === "accepted" && <form onSubmit={e => {
      e.preventDefault();
      const photo = new FormData(e.currentTarget).get("photo");
      if (photo instanceof File) action("evidence/" + id, photo);
    }}>
      <small>{t("privacy")}</small>
      <input type="file" name="photo" aria-label={t("photo")} accept="image/jpeg,image/png,image/webp" required />
      <button className="primary">{t("upload")}</button>
    </form>}
    {!sent && (status === "offered" || status === "accepted") && <>
      <button onClick={() => { if (confirm(t("declineConfirm"))) respond("reject"); }}>{t("decline")}</button>
      <button className="plain" onClick={() => respond("protect")}>{t("protect")}</button>
    </>}
    {(status === "submitted" || m.rating !== null) &&
      <Photo id={id} roomId={roomId} auto={sent && status === "submitted"} />}
    {sent && status === "submitted" && <fieldset>
      <legend>{t("rate")}</legend>
      <div className="grid grid-cols-5 gap-1">{[1,2,3,4,5].map(rating =>
        <button className="px-1" key={rating} onClick={() => {
          if (confirm("★ " + rating + "/5 · " + t("rateConfirm"))) action("rate", {id, rating});
        }}>{rating} ★</button>)}</div>
    </fieldset>}
  </article>;
}

export function Game({ play, settings, action, roomId, recipient }: {
  play: Play; settings: Settings; action: Action; roomId: string;
  recipient: NonNullable<Dashboard["recipient"]>;
}) {
  const rate = play.sent[0]?.status === "submitted";
  const [sent, setSent] = useState(rate);
  const {day, received_notes: notes} = play;
  const list = sent ? play.sent : play.received;
  const current = list.filter(m => m.day === day);
  const past = list.filter(m => m.day !== day);
  const respond = ["accepted", "offered"].includes(play.received[0]?.status);
  const cards = (items: Mission[]) => items.map(m =>
    <MissionCard key={m.id} m={m} sent={sent} action={action} roomId={roomId} />);
  return <>
    <section className="match">
      <strong>{day ? t("day") + " " + day + " / " + settings.days : t("ended")}</strong>
      <h1>{t("score")} · {play.score}</h1>
      {day > 0 && <small>{t("until")} {new Date(play.cutoff).toLocaleString(i18next.language,
        {timeZone: settings.timezone, dateStyle: "medium", timeStyle: "short"})} · {settings.timezone}</small>}
      <button className="plain" onClick={() => action("me")}>↻ {t("refresh")}</button>
    </section>
    <div className="grid grid-cols-2 gap-2">
      <button aria-pressed={!sent} onClick={() => setSent(false)}>{t("inbox")}{respond && " · " + t("yourTurn")}</button>
      <button aria-pressed={sent} onClick={() => setSent(true)}>{t("outbox")}{rate && " · " + t("rate")}</button>
    </div>
    <div>
      <small>{t("active")}</small>
      <h2>{recipient.avatar} {recipient.nickname}</h2>
      <p className="whitespace-pre-wrap">{recipient.wishlist}</p>
    </div>
    {!sent && <section>
      <h2>{t("notes")}</h2>
      {!notes.length && <p>{t("noNotes")}</p>}
      {notes.map(n => <blockquote key={n.day}>
        <small>{t("day")} {n.day}</small>
        {n.sweet && sweets[n.sweet] + " "}{n.body}
      </blockquote>)}
    </section>}
    {sent && day > 0 && (play.sent_note ? <p>{t("note_sent")}</p> :
      <details><summary>{t("note")}</summary><NoteForm day={day} action={action} /></details>)}
    <h2>{t("missions")}</h2>
    {sent && day > 0 && (play.next_attempt ?
      <OfferForm key={play.next_attempt} play={play} action={action} /> :
      current[0] && ["rated", "rejected", "protected"].includes(current[0].status) &&
        <small>{t("completeDay")}</small>)}
    {!current.length && !sent && day > 0 && <p>{t("noMissions")}</p>}
    {cards(current)}
    {past.length > 0 && <details><summary>{t("earlier")}</summary>{cards(past)}</details>}
  </>;
}
