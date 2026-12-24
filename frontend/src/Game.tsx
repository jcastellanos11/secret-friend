import { ConfirmButton } from "./Confirmation";
import { LoadingButton, LoadingStatus, useSlowRequest } from "./Spinner";
import { ScoreHistory } from "./ScoreHistory";
import { DailyTasks } from "./DailyTasks";
import { useEffect, useId, useState } from "react";
import i18next from "i18next";
import { awaitingPublication, request, restoreSession, type Dashboard, type FinalNote, type Mission, type Play, type SecondReviewResult } from "./api";
import { SurpriseJar } from "./SurpriseJar";
import { gifts, giftGroups } from "./gifts";
import { Photo, Report, type Action } from "./Safety";

const t = (key: string) => i18next.t(key);

const text = (prompt: Mission["prompt"]) => prompt.custom ?? prompt[i18next.language] ?? prompt.en;

function GiftPicker() {
  return <fieldset>
    <legend>{t("sweet")}</legend>
    <label className="flex items-center gap-2">
      <input type="radio" name="sweet" value="" defaultChecked />{t("none")}
    </label>
    {Object.entries(giftGroups).map(([category, group]) => <div key={category}>
      <small className="my-2">{t(category)}</small>
      <div className="grid grid-cols-4 sm:grid-cols-8 gap-1">
        {Object.entries(group).map(([key, icon]) => <label className="avatar" key={key}>
          <input className="sr-only" type="radio" name="sweet" value={key} aria-label={t(key)} />
          <span title={t(key)}>{icon}</span>
        </label>)}
      </div>
    </div>)}
  </fieldset>;
}

function NoteForm({ day, action }: {day: number; action: Action}) {
  return <form className="panel" onSubmit={e => {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    action("notes", {day, body: fields.get("body"), sweet: fields.get("sweet") || null});
  }}>
    <label>{t("note")}<textarea name="body" required maxLength={500} rows={3} /></label>
    <small>{t("anonymous")}</small>
    <GiftPicker />
    <LoadingButton actionKey="notes" className="primary">{t("sendNote")}</LoadingButton>
  </form>;
}

function FinalSentNotes({roomId, revision, empty}: {roomId: string; revision: number; empty: boolean}) {
  const [notes, setNotes] = useState<FinalNote[]>();
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const loading = !notes && !failed;
  const slow = useSlowRequest(loading);
  useEffect(() => {
    const controller = new AbortController();
    request<FinalNote[]>("final-notes/sent", undefined, restoreSession(), roomId, controller.signal)
      .then(items => {
        if (controller.signal.aborted) return;
        setNotes(items);
        setFailed(false);
      }, () => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [roomId, revision, retry]);

  return <>
    {loading && <LoadingStatus slow={slow} />}
    {failed && <button onClick={() => {
      setFailed(false);
      setRetry(value => value + 1);
    }}>{t("tryAgain")}</button>}
    {empty && notes?.length === 0 && !failed && <p>{t("noNotes")}</p>}
    {notes?.map(note => <blockquote key={note.id} className="finale-coral">
      <small>{t("final_note")}</small>
      <span aria-label={t(note.sweet ?? "letter")} role="img" className="text-3xl">{gifts[note.sweet ?? "letter"]}</span>
      <p className="whitespace-pre-wrap">{note.body}</p>
    </blockquote>)}
  </>;
}

export function OfferForm({ play, action, members }: {play: Play; action: Action; members?: Dashboard["members"]}) {
  const choices = members ? play.bonus_choices : play.choices;
  const [choice, setChoice] = useState(play.suggestion && !members ? play.suggestion : Object.keys(choices)[0]);
  const [custom, setCustom] = useState(false);
  return <form className="panel" onSubmit={e => {
    e.preventDefault();
    const payload = custom ? {custom: new FormData(e.currentTarget).get("custom")} : {catalog_id: choice};
    if (members) action("bonus-missions", {...payload, player_id: new FormData(e.currentTarget).get("player_id")});
    else action("missions", {day: play.day, attempt: play.next_attempt, ...payload});
  }}>
    <h2>{t(members ? "assignBonus" : "newMission")}</h2>
    {members && <label>{t("finalNoteRecipient")}<select name="player_id" required defaultValue="">
      <option value="" disabled>{t("finalNoteChoose")}</option>
      {members.map(member => <option key={member.id} value={member.id}>{member.avatar} {member.nickname}</option>)}
    </select></label>}
    <div className="flex flex-wrap gap-2">
      <button type="button" aria-pressed={!custom} onClick={() => setCustom(false)}>{t("choose")}</button>
      <button type="button" onClick={() => {
        setCustom(false);
        const ids = Object.keys(choices).filter(id => id !== choice);
        setChoice(ids[Math.floor(Math.random() * ids.length)] ?? play.suggestion!);
      }}>{t("random")}</button>
      <button type="button" aria-pressed={custom} onClick={() => setCustom(true)}>{t("custom")}</button>
    </div>
    {custom ? <textarea name="custom" required maxLength={300} aria-label={t("custom")} /> : <>
      <select value={choice} aria-label={t("choose")} onChange={e => setChoice(e.target.value)}>
        {Object.entries(choices).map(([id, prompt]) =>
          <option value={id} key={id}>{text(prompt)}</option>)}
      </select>
      <p>{text(choices[choice])}</p>
    </>}
    <LoadingButton actionKey={members ? "bonus-missions" : "missions"} className="primary">{t("sendMission")}</LoadingButton>
  </form>;
}

function MissionDeadline({deadline, label}: {deadline: string; label: string}) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const minutes = Math.max(0, Math.ceil((Date.parse(deadline) - now) / 60_000));
  const remaining = minutes
    ? i18next.t("missionTimeRemaining", {hours: Math.floor(minutes / 60), minutes: minutes % 60})
    : t("missionDeadlineReached");
  return <small className="mission-countdown">
    {t(label)} · {remaining}
  </small>;
}

function ReplaceEvidence({path, action}: {path: string; action: Action}) {
  return <details>
    <summary>{t("replacePhoto")}</summary>
    <form onSubmit={event => {
      event.preventDefault();
      const photo = new FormData(event.currentTarget).get("photo");
      if (photo instanceof File) action(path, photo);
    }}>
      <small>{t("replacePhotoHelp")}</small>
      <input type="file" name="photo" aria-label={t("replacePhoto")} accept="image/jpeg,image/png,image/webp" required />
      <LoadingButton actionKey={path} className="primary">{t("replacePhoto")}</LoadingButton>
    </form>
  </details>;
}

function CompensationMissions({play, roomId, action, bonus = false}: {play: Play; roomId: string; action: Action; bonus?: boolean}) {
  const missions = (bonus ? play.bonus : play.compensation) ?? [];
  const reviewing = (bonus ? play.bonus_reviews : play.compensation_reviews) ?? [];
  const source = bonus ? "bonus-evidence" : "compensation-evidence";
  const evaluate = bonus ? "bonus-evaluate" : "compensation-evaluate";
  const today = missions.filter(mission => mission.day === play.day || (bonus && Boolean(mission.deadline)));
  const past = missions.filter(mission => mission.day !== play.day && !(bonus && mission.deadline));
  const cards = (items: typeof missions) => items.map(mission => <article key={mission.id} className="panel">
    <small>{bonus && t("bonusMission") + " · "}{t("day")} {mission.day} · {t("compensation_" + mission.status)}
      {mission.rating !== null && " · ★ " + mission.rating + "/5"}</small>
    <strong className="whitespace-pre-wrap">{text(mission.prompt)}</strong>
    {mission.deadline && <MissionDeadline deadline={mission.deadline}
      label={mission.status === "offered" ? "completionTime" : "waitingEvaluationTime"} />}
    {mission.status === "offered" && <form onSubmit={e => {
      e.preventDefault();
      const file = new FormData(e.currentTarget).get("photo");
      if (file instanceof File) action(source + "/" + mission.id, file);
    }}>
      <small>{t("compensationPrivacy")}</small>
      <input type="file" name="photo" aria-label={t("photo")} accept="image/jpeg,image/png,image/webp" required />
      <LoadingButton actionKey={source + "/" + mission.id} className="primary">{t("upload")}</LoadingButton>
    </form>}
    {mission.has_photo && <>
      <Photo source={source} id={mission.id} roomId={roomId} auto={false} enlarge key={mission.photo_revision} />
      {mission.replace_until && <ReplaceEvidence key={"replace:" + mission.photo_revision}
        path={source + "/" + mission.id + "/replace"} action={action} />}
      <ConfirmButton label={t("withdraw")} consequence={t("confirmEvidenceDelete")} tone="danger"
        execute={() => action("withdraw", {id: mission.id}, "withdraw:" + mission.id)} />
    </>}
  </article>);

  return <section className={bonus ? "panel second-review-section" : "panel compensation-section"}>
    <h2>{t(bonus ? "bonusMission" : "compensationMissions")}</h2>
    <small>{t(bonus ? "bonusHelp" : "compensationTiming")}</small>
    {!!reviewing.length && <section className="grid gap-2">
      <h3>{t("compensationReviewHeading")}</h3>
      {reviewing.map(review => <article key={review.id} className="panel">
        <small>{t(bonus ? "bonusHostEvaluation" : "compensationReviewSystem")}</small>
        <MissionDeadline deadline={review.deadline} label="evaluationTime" />
        <p className="whitespace-pre-wrap">{text(review.prompt)}</p>
        <Photo source={source} id={review.id} roomId={roomId} auto enlarge />
        <Report kind="photo" target={review.id} action={action} />
        <fieldset>
          <legend>{t("secondReviewSubmit")}</legend>
          <div className="grid grid-cols-5 gap-1">{[1, 2, 3, 4, 5].map(rating => {
            const key = `compensation-evaluate:${review.id}:${rating}`;
            return <LoadingButton className="px-1" key={rating} actionKey={key} onClick={() => {
              if (confirm("★ " + rating + "/5 · " + t("rateConfirm"))) {
                action(evaluate, {id: review.id, rating}, key);
              }
            }}>{rating} ★</LoadingButton>;
          })}</div>
        </fieldset>
      </article>)}
    </section>}
    {!!today.length && <p>{i18next.t("compensationProgress", {
      submitted: today.filter(m => ["submitted", "rated", "auto_rated"].includes(m.status)).length,
      total: today.length,
    })}</p>}
    {!missions.length && !reviewing.length && <p>{t("compensationEmpty")}</p>}
    {cards(today)}
    {!!past.length && <details><summary>{t("earlier")}</summary>{cards(past)}</details>}
  </section>;
}

function MissionCard({ m, sent, roomId, action, hidden, canReview, review, limits }: {
  hidden: boolean; canReview?: boolean; review?: SecondReviewResult;
  m: Mission; sent: boolean; roomId: string; action: Action;
  limits: Play["mission_limits"];
}) {
  const {id, status} = m;
  const respond = (decision: string) => action("decision", {id, decision}, `decision:${id}:${decision}`);
  return <article className="panel mission" data-status={status}>
    <small className="mission-status">{t("day")} {m.day} · {t(status)} {m.rating && "★ " + m.rating + "/5"}</small>
    {m.deadline && !hidden && <MissionDeadline deadline={m.deadline} label={status === "submitted"
      ? (sent ? "evaluationTime" : "waitingEvaluationTime")
      : sent ? "waitingCompletionTime" : "completionTime"} />}
    {review && <div className="second-review-summary">
      <strong>{t("secondReviews")} · {t("secondReviewStatus_" + review.status)}</strong>
      {review.deadline && <MissionDeadline deadline={review.deadline} label="waitingReviewTime" />}
      {review.status === "completed" && <dl>
        <div><dt>{t("secondReviewOriginal")}</dt><dd>{m.rating}/5</dd></div>
        <div><dt>{t("secondReviewAnonymousRating")}</dt><dd>{review.rating}/5</dd></div>
        <div><dt>{t("secondReviewDefinitive")}</dt><dd>{review.definitive}/5</dd></div>
      </dl>}
    </div>}
    {canReview && <LoadingButton actionKey={"second-review:" + id} onClick={() => {
      if (confirm(t("secondReviewConfirm"))) action("second-reviews/request", {id}, "second-review:" + id);
    }}>{t("secondReviewRequest")}</LoadingButton>}
    {status !== "protected" && <strong className="whitespace-pre-wrap">{text(m.prompt)}</strong>}
    {!sent && status === "offered" &&
      <LoadingButton actionKey={`decision:${id}:accept`} className="primary" onClick={() => respond("accept")}>{t("take")}</LoadingButton>}
    {!sent && status === "accepted" && <form onSubmit={e => {
      e.preventDefault();
      const photo = new FormData(e.currentTarget).get("photo");
      if (photo instanceof File) action("evidence/" + id, photo);
    }}>
      <small>{t("privacy")} {t("retention")}</small>
      <input type="file" name="photo" aria-label={t("photo")} accept="image/jpeg,image/png,image/webp" required />
      <LoadingButton actionKey={"evidence/" + id} className="primary">{t("upload")}</LoadingButton>
    </form>}
    {!sent && (status === "offered" || status === "accepted") && <>
      {limits.rejections_left > 0 ? <ConfirmButton label={t("decline")} consequence={t("confirmMissionReject")} tone="danger"
        execute={() => respond("reject")} /> : <small>{t("missionRejectionLimit")}</small>}
      <ConfirmButton className="plain" label={t("protect")} consequence={t("confirmMissionCancel")}
        execute={() => respond("protect")} />
    </>}
    {!sent && ["offered", "accepted", "protected"].includes(status) &&
      <Report kind="mission" target={id} action={action} />}
    {hidden && <small>{t("photoHidden")}</small>}
    {!hidden && (status === "submitted" || m.rating !== null) && <>
      <Photo id={id} roomId={roomId} auto={sent && status === "submitted"} key={m.photo_revision} />
      {!sent && m.replace_until && <ReplaceEvidence key={"replace:" + m.photo_revision}
        path={"evidence/" + id + "/replace"} action={action} />}
      {sent ? <Report kind="photo" target={id} action={action} /> :
        <ConfirmButton className="plain" label={t("withdraw")} consequence={t("confirmEvidenceDelete")} tone="danger"
          execute={() => action("withdraw", {id}, "withdraw:" + id)} />}
    </>}
    {!hidden && sent && status === "submitted" && <fieldset>
      <legend>{t("rate")}</legend>
      <div className="grid grid-cols-5 gap-1">{[1,2,3,4,5].map(rating =>
        <LoadingButton actionKey={`rate:${id}:${rating}`} className="px-1" key={rating} disabled={!m.photo_revision} onClick={() => {
          if (confirm("★ " + rating + "/5 · " + t("rateConfirm"))) {
            action("rate", {id, rating, photo_revision: m.photo_revision}, `rate:${id}:${rating}`);
          }
        }}>{rating} ★</LoadingButton>)}</div>
    </fieldset>}
  </article>;
}

export type View = "dashboard" | "notes" | "sent" | "missions" | "assigned" | "secondReviews" | "compensation" | "bonus" | "event" | "gallery" | "album" | "results" | "ceremony" | "voting" | "finalNotes" | "profile";

function PrivacyToggle({revealed, detailsId, label, toggle}: {
  revealed: boolean; detailsId: string; label: string; toggle: () => void;
}) {
  return <button type="button" className="recipient-toggle" aria-expanded={revealed} aria-controls={detailsId}
        aria-label={label}
        onClick={toggle}>
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
          {revealed ? <>
            <path d="M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.9 5.2A11 11 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3 3.6M6.2 6.2A18 18 0 0 0 2 12s4 7 10 7a10 10 0 0 0 4.8-1.3" />
          </> : <>
            <path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7Z" />
            <circle cx="12" cy="12" r="3" />
          </>}
        </svg>
      </button>;
}

function PrivateScore({score, history}: {score: number; history: () => void}) {
  const [revealed, setRevealed] = useState(false);
  const detailsId = useId();
  return <section className="panel home-private-score">
    <div className="flex items-center justify-center gap-1">
      <h2>{t("yourScore")}</h2>
      <PrivacyToggle revealed={revealed} detailsId={detailsId}
        label={t(revealed ? "hideScore" : "showScore")} toggle={() => setRevealed(value => !value)} />
    </div>
    <div id={detailsId} hidden={!revealed}>
      {revealed && <strong className="recipient-reveal">{score}</strong>}
    </div>
    <button type="button" className="plain" aria-haspopup="dialog" onClick={history}>{t("scoreHistory")}</button>
  </section>;
}

function PrivateRecipient({recipient, compact}: {
  recipient: NonNullable<Dashboard["recipient"]>; compact: boolean;
}) {
  const [revealed, setRevealed] = useState(false);
  const detailsId = useId();
  return <section className={compact ? "panel text-center recipient-compact" : "panel text-center"}>
    <div className="flex items-center justify-center gap-2">
      {compact && !revealed && <span className="text-xl" aria-hidden="true">🎁</span>}
      <h2>{t("active")}</h2>
      <PrivacyToggle revealed={revealed} detailsId={detailsId}
        label={t(revealed ? "hideRecipient" : "showRecipient")} toggle={() => setRevealed(value => !value)} />
    </div>
    {!revealed && !compact && <div>
      <span className="block text-3xl" aria-hidden="true">🎁</span>
      <p className="mt-1">{t("recipientHidden")}</p>
    </div>}
    <div id={detailsId} hidden={!revealed}>
      {revealed && <div className="recipient-reveal">
        <h3 className="text-lg font-bold"><span className="block text-3xl mb-1">{recipient.avatar}</span>{recipient.nickname}</h3>
        {recipient.wishlist && <p className="mt-2 whitespace-pre-wrap">{recipient.wishlist}</p>}
      </div>}
    </div>
  </section>;
}

function BonusAssignment({data, action}: {data: Dashboard; action: Action}) {
  const [open, setOpen] = useState(false);
  return <>
    <button type="button" className="primary" aria-expanded={open} onClick={() => setOpen(!open)}>
      🎁 {t("assignBonus")}
    </button>
    {open && <OfferForm play={data.play!} members={data.members} action={action} />}
  </>;
}

export function Game({ data, action, roomId, roomRefresh, view, go }: {
  data: Dashboard; action: Action; roomId: string; roomRefresh: number; view: View; go: (view: View) => void;
}) {
  const {play, settings, recipient} = data;
  const [showHistory, setShowHistory] = useState(false);
  if (!play) return <>
    <h1>{t(view === "dashboard" ? data.state : view)}</h1>
    {view !== "dashboard" && <p>{t("startsSoon")}</p>}
    <p>{t("start")} · {settings.start_date} · {settings.timezone}</p>
    <p>{t("players")} · {data.members.length}/{settings.capacity}</p>
    <button className="primary" onClick={() => go("event")}>{t("event")} →</button>
  </>;

  const {day} = play;
  const rate = play.sent.some(mission => mission.status === "submitted" && !play.hidden_photos.includes(mission.id));
  const waiting = awaitingPublication(play.finale);
  const match = waiting ? null : recipient
    ? <PrivateRecipient key={`${roomId}:${roomRefresh}:${view}`} recipient={recipient} compact={view === "dashboard"} />
    : <p>{t("suspended")}</p>;

  if (view === "dashboard") {
    const today = day || settings.days;
    return <>
      <section className="match">
        <strong>{day ? t("day") + " " + day + " / " + settings.days : t("ended")}</strong>
        <progress className="block w-full my-3 h-2" aria-label={t("day")} max={settings.days} value={today} />
        {day > 0 && <small>{t("until")} {new Date(play.cutoff).toLocaleString(i18next.language,
          {timeZone: settings.timezone, dateStyle: "medium", timeStyle: "short"})} · {settings.timezone}</small>}
      </section>
      <div className="home-private-grid">
        <PrivateScore key={roomId} score={play.score} history={() => setShowHistory(true)} />
        {recipient ? <PrivateRecipient key={roomId} recipient={recipient} compact /> :
          <section className="panel text-center"><h2>{t("active")}</h2><p>{t("suspended")}</p></section>}
      </div>
      {showHistory && <ScoreHistory roomId={roomId} timezone={settings.timezone}
        members={data.members} me={data.me} revision={roomRefresh} close={() => setShowHistory(false)} />}
      <DailyTasks play={play} hasRecipient={Boolean(recipient)} go={go} />
      {play.finale?.standings && !waiting && <button className="primary" onClick={() => go("results")}>
        <span aria-hidden="true">🏆</span> {t("trophyRoom")} →
      </button>}
      <button type="button" className="gallery-shortcut" onClick={() => go("gallery")}>
        <span className="gallery-shortcut-copy">
          <strong>{t("galleryMoments")}</strong>
          <span className="gallery-shortcut-cta">{t("exploreGallery")} <span aria-hidden="true">→</span></span>
        </span>
        <span className="gallery-shortcut-art" aria-hidden="true">
          <span className="gallery-polaroid"><span>🌻</span></span>
          <span className="gallery-polaroid"><span>🦊</span></span>
          <span className="gallery-polaroid"><span>🎂</span></span>
        </span>
      </button>
      <section className="grid gap-2">
        <h2>{t("day")} {today} · {t("activity")}</h2>
        <div className="grid grid-cols-2 gap-2">
          <button onClick={() => go("notes")}>
            <span className="block text-2xl mb-1" aria-hidden="true">💌</span>
            {t("notesTab")}
            <small>{t("inbox")} · {play.received_notes.filter(n => n.day === today).length}</small>
            <small>{t("sent")} · {play.sent_notes.filter(n => n.day === today).length}</small>
          </button>
          <button onClick={() => go("missions")}>
            <span className="block text-2xl mb-1" aria-hidden="true">🚀</span>
            {t("missions")}
            <small>{t("inbox")} · {play.received.filter(m => m.day === today).length}</small>
            <small>{t("assigned")} · {play.sent.filter(m => m.day === today).length}</small>
          </button>
        </div>
      </section>
      {play.finale && <div className="grid gap-2">
        {!play.finale.standings && <button className="finale-voting" onClick={() => go("voting")}>🔮 {t("voting")} →</button>}
        {play.finale.can_send_notes && <button className="finale-coral" onClick={() => go("finalNotes")}>
          💌 {t("sendFinalNote")} →
        </button>}
        {play.finale.album_open && (play.finale.can_upload || !day) && <button onClick={() => go("album")}>{t("album")} →</button>}
      </div>}
      {play.warnings.map((reason, i) => <p className="panel text-orange-900" key={i}>
        {t("warning")} · {t(reason)}
      </p>)}
      {!!play.cases?.length && <button onClick={() => go("event")}>{t("review")} →</button>}
    </>;
  }

  const sendingFinal = view === "finalNotes";
  const notes = view === "notes" || view === "sent" || sendingFinal;
  const sent = view === "sent" || view === "assigned";
  const reviewing = view === "secondReviews";
  const compensating = view === "compensation";
  const bonus = view === "bonus";
  const heading = t(notes ? "notes" : "missions");
  const tabs = <>
    <h1>{heading}</h1>
    <div role="group" aria-label={heading} className="grid grid-cols-2 gap-2">
      <button aria-pressed={!sent && !sendingFinal && !reviewing && !compensating && !bonus} onClick={() => go(notes ? "notes" : "missions")}>{t("inbox")}</button>
      <button aria-pressed={sent} onClick={() => go(notes ? "sent" : "assigned")}>
        {t(notes ? "sent" : "assigned")}{!notes && rate && " ★"}
      </button>
      {notes && play.finale?.can_send_notes && <button className="finale-coral col-span-2"
        aria-pressed={sendingFinal} onClick={() => go("finalNotes")}>💌 {t("sendFinalNote")}</button>}
      {!notes && <>
        <button aria-pressed={bonus} onClick={() => go("bonus")}>{t("bonusMission")}</button>
        <button className="second-review-tab" aria-pressed={reviewing} onClick={() => go("secondReviews")}>
          {t("secondReviews")}{!!play.assigned_reviews?.length && " · " + play.assigned_reviews.length}
        </button>
        <button className="compensation-tab" aria-pressed={compensating} onClick={() => go("compensation")}>
          {t("compensationMissions")}
        </button>
      </>}
    </div>
    {sent && match}
  </>;

  if (notes) {
    if (sendingFinal) {
      const finale = play.finale;
      return <>{tabs}
        {finale?.can_send_notes ? <form key={finale.notes_sent} className="panel finale-coral" onSubmit={event => {
          event.preventDefault();
          const fields = new FormData(event.currentTarget);
          action("final-notes", {recipient: fields.get("recipient"), body: fields.get("body"), sweet: fields.get("sweet") || null});
        }}>
          <h2>{t("sendFinalNote")}</h2>
          <p>{t("finalNoteHelp")}</p>
          <strong>{finale.notes_sent}/{finale.note_limit}</strong>
          {finale.notes_sent < finale.note_limit ? <>
            <label>{t("finalNoteRecipient")}
              <select name="recipient" defaultValue="" required>
                <option value="" disabled>{t("finalNoteChoose")}</option>
                {data.members.filter(member => member.id !== data.me).map(member =>
                  <option key={member.id} value={member.id}>{member.avatar} {member.nickname}</option>)}
              </select>
            </label>
            <label>{t("note")}<textarea name="body" maxLength={500} rows={3} required /></label>
            <GiftPicker />
            <LoadingButton actionKey="final-notes" className="primary">{t("sendFinalNote")}</LoadingButton>
          </> : <p>{t("finalNotesLimit")}</p>}
        </form> : <p>{t("finalNotesClosed")}</p>}
      </>;
    }
    if (!sent) return <>{tabs}
      <SurpriseJar notes={play.received_notes} roomId={roomId} memberId={data.me}
        profile={data.members.find(member => member.id === data.me)}
        hasFinale={Boolean(play.finale)} revision={roomRefresh} action={action} />
    </>;
    const list = play.sent_notes;
    return <>
      {tabs}
      {recipient && day > 0 && (play.sent_note ? <p>{t("note_sent")}</p> :
        <NoteForm day={day} action={action} />)}
      {play.finale ? <FinalSentNotes key={roomId} roomId={roomId} revision={roomRefresh} empty={!list.length} />
        : !list.length && <p>{t("noNotes")}</p>}
      {list.map(n => <blockquote key={n.day}>
        <small>{t("day")} {n.day}</small>
        {n.sweet && <span aria-label={t(n.sweet)} role="img" className="text-3xl">{gifts[n.sweet]}</span>}
        {n.body}
      </blockquote>)}
    </>;
  }

  if (bonus) return <>{tabs}<CompensationMissions play={play} roomId={roomId} action={action} bonus /></>;

  if (compensating) return <>{tabs}<CompensationMissions play={play} roomId={roomId} action={action} /></>;

  if (reviewing) return <>
    {tabs}
    <section className="panel second-review-section">
      <h2>{t("secondReviews")}</h2>
      {!play.assigned_reviews?.length && <p>{t("secondReviewEmpty")}</p>}
      {play.assigned_reviews?.map(review => <article key={review.id} className="panel">
        <strong>{t("secondReviewSystem")}</strong>
        <MissionDeadline deadline={review.deadline} label="evaluationTime" />
        <p className="whitespace-pre-wrap">{text(review.prompt)}</p>
        <Photo source="second-reviews" id={review.id} roomId={roomId} auto enlarge />
        <fieldset>
          <legend>{t("secondReviewSubmit")}</legend>
          <div className="grid grid-cols-5 gap-1">{[1, 2, 3, 4, 5].map(rating =>
            <LoadingButton className="px-1" key={rating} actionKey={`second-review-eval:${review.id}:${rating}`}
              onClick={() => {
                if (confirm("★ " + rating + "/5 · " + t("rateConfirm"))) {
                  action("second-reviews/evaluate", {id: review.id, rating}, `second-review-eval:${review.id}:${rating}`);
                }
              }}>{rating} ★</LoadingButton>)}</div>
        </fieldset>
      </article>)}
    </section>
  </>;

  const list = sent ? play.sent : play.received;
  const current = list.filter(m => m.day === day || (day > 0 && m.deadline));
  const past = list.filter(m => m.day !== day && !(day > 0 && m.deadline));
  const cards = (items: Mission[]) => items.map(m =>
    <MissionCard hidden={play.hidden_photos.includes(m.id)} limits={play.mission_limits}
      canReview={!sent && Boolean(play.review_requests?.[m.id])}
      review={!sent ? play.review_results?.[m.id] : undefined} key={m.id} m={m} sent={sent} action={action} roomId={roomId} />);
  return <>
    {tabs}
    {sent && day > 0 && <>
      {data.members.some(member => member.id === data.me && member.role === "host") &&
        <BonusAssignment key={roomRefresh} data={data} action={action} />}
      <small>{t("taskAssignmentProgress")} · {play.mission_limits.assigned}/{play.mission_limits.assignments}</small>
      {play.next_attempt !== null ? <OfferForm key={play.next_attempt} play={play} action={action} /> :
        <small>{t(play.mission_limits.assignment_block ?? "mission_blocked")}</small>}
    </>}
    {!current.length && !sent && day > 0 && <p>{t("noMissions")}</p>}
    {cards(current)}
    {past.length > 0 && <details><summary>{t("earlier")}</summary>{cards(past)}</details>}
  </>;
}
