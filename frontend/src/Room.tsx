import { ConfirmButton } from "./Confirmation";
import { LoadingButton } from "./Spinner";
import { ChristmasConfetti, Confetti } from "./Confetti";
import { ScoringGuide } from "./ScoringGuide";
import { Ceremony } from "./Ceremony";
import { VotingPanel } from "./Finale";
import { TrophyRoom } from "./TrophyRoom";
import { Safety, type Action } from "./Safety";
import { Gallery } from "./Gallery";
import { createGalleryCache } from "./galleryPhotos";
import { Game, OfferForm, type View } from "./Game";
import { useEffect, useMemo, useRef, useState } from "react";
import i18next from "i18next";
import { apiUrl, awaitingPublication, restoreSession, type Dashboard, type Settings } from "./api";

const t = (key: string) => i18next.t(key);
const avatars = ["🦊", "🐼", "🐸", "🐙", "🦉", "🐯", "🐳", "🐝", "🐱", "🐶", "🐰", "🐨", "🦝", "🐧", "🦦", "🦄"];

export function LinkField({ label, url }: {label: string; url: string}) {
  const [feedback, setFeedback] = useState("copy");
  return <div className="link">
    <label>{t(label)}
      <input readOnly value={url} onFocus={e => e.target.select()} />
    </label>
    <button type="button" onClick={async () => {
      try {
        await navigator.clipboard.writeText(url);
        setFeedback("copied");
      } catch { setFeedback("manual"); }
    }}>{t(feedback)}</button>
  </div>;
}

function Wishes({ text = "" }) {
  return <label>{t("wishlist")}
    <textarea name="wishlist" maxLength={500} rows={3} defaultValue={text} />
    <small>{t("wishHelp")}</small>
  </label>;
}

export function PasswordFields({ login = false }: { login?: boolean }) {
  return <>
    <label>{t(login ? "password" : "newPassword")}
      <input name="password" type="password" required autoComplete={login ? "current-password" : "new-password"} />
    </label>
    {!login && <>
      <small>{t("length")}</small>
      <label>{t("confirmation")}
        <input name="confirmation" type="password" required autoComplete="new-password" />
      </label>
    </>}
  </>;
}

export function Profile({ username }: {username: string}) {
  return <>
    <h2>{t("profile")}</h2>
    <label>{t("nickname")}
      <input name="nickname" required maxLength={32} autoComplete="nickname"
        defaultValue={Array.from(username).slice(0, 32).join("")} />
    </label>
    <AvatarPicker />
    <Wishes />
  </>;
}

export function Configuration() {
  const [gifts, setGifts] = useState(false);
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return <>
    <h2>{t("settings")}</h2>
    <div className="pair">
      <label>{t("days")}<input name="days" type="number" min={5} max={14} defaultValue={7} required /></label>
      <label>{t("capacity")}<input name="capacity" type="number" min={4} max={20} defaultValue={20} required /></label>
    </div>
    <label>{t("timezone")}
      <input name="timezone" list="zones" defaultValue={zone} required />
      <datalist id="zones">
        {["UTC", ...Intl.supportedValuesOf("timeZone")].map(z => <option key={z}>{z}</option>)}
      </datalist>
    </label>
    <label>{t("start")}<input name="start_date" type="date" required /></label>
    <small>{t("timing")}</small>
    <div className="pair">
      <label>{t("finalActivityCutoff")}<input name="vote_time" type="time" defaultValue="18:00" required /></label>
      <label>{t("votingCloses")}<input name="vote_close_time" type="time" defaultValue="19:00" required /></label>
      <label>{t("reveal")}<input name="reveal_time" type="time" defaultValue="20:00" required /></label>
    </div>
    <label className="flex items-center gap-3 py-2">
      <input type="checkbox" name="teasing" defaultChecked />{t("teasing")}
    </label>
    <label className="flex items-center gap-3 py-2">
      <input type="checkbox" checked={gifts} onChange={e => setGifts(e.target.checked)} />{t("gifts")}
    </label>
    {gifts && <>
      <div className="pair">
        <label>{t("min")}<input type="number" name="minimum" min="0" step="0.01" required /></label>
        <label>{t("max")}<input type="number" name="maximum" min="0.01" step="0.01" required /></label>
      </div>
      <label>{t("currency")}<input name="currency" placeholder="USD" pattern="[a-zA-Z]{3}" maxLength={3} required /></label>
    </>}
  </>;
}

export function Summary({ settings: s, event = false }: { settings: Settings; event?: boolean }) {
  // The server provides a room-local calendar date. Use UTC only for date arithmetic and display.
  const start = new Date(s.start_date + "T00:00:00Z");
  const final = new Date(start);
  final.setUTCDate(final.getUTCDate() + s.days - 1);
  const format = new Intl.DateTimeFormat(i18next.language, {dateStyle: "medium", timeZone: "UTC"});
  const rows = [
    ...(!event ? ([["start", s.start_date + " · 00:00"], ["capacity", s.capacity]] as const) : []),
    ["timezone", s.timezone], ["days", s.days],
    ["finalActivityCutoff", s.vote_time.slice(0, 5)],
    ["votingCloses", (s.vote_close_time ?? s.reveal_time).slice(0, 5)], ["reveal", s.reveal_time.slice(0, 5)],
    ...(!event ? ([["teasing", t(s.teasing ? "enabled" : "off")]] as const) : []),
    ["gifts", s.currency ? `${s.minimum} – ${s.maximum} ${s.currency}` : t("off")],
  ] as const;
  return <dl>
    {event && <div className="event-dates">
      <div><dt>{t("start")}</dt><dd>{format.format(start)}</dd></div>
      <div><dt>{t("finalDate")}</dt><dd>{format.format(final)}</dd></div>
    </div>}
    {rows.map(([key, value]) =>
    <div key={key}><dt>{t(key)}</dt><dd>{value}</dd></div>
  )}</dl>;
}

function AvatarPicker({current = avatars[0]}) {
  return (
    <fieldset>
      <legend>{t("avatar")}</legend>
      <div className="grid grid-cols-4 gap-2">
        {avatars.map(icon => <label className="avatar" key={icon}>
          <input className="sr-only" type="radio" name="avatar" value={icon} defaultChecked={icon === current} />
          <span>{icon}</span>
        </label>)}
      </div>
    </fieldset>
  );
}

const tabs = [
  ["dashboard", "dashboard", "M3 10 12 3l9 7v11h-7v-7h-4v7H3Z"],
  ["gallery", "galleryTab", "M3 4h18v16H3ZM3 16l5-5 4 4 3-3 6 6M15 8h.01"],
  ["notes", "notesTab", "M3 5h18v14H3ZM3 6l9 7 9-7"],
  ["missions", "missions", "M8 4H4v17h16V4h-4M8 2h8v5H8Zm0 12 3 3 5-6"],
  ["event", "event", "M3 5h18v16H3ZM3 10h18M8 3v4m8-4v4M8 15h2m4 0h2"],
] as const;

export function Room({ roomId, roomRefresh, data, action, username, view, go, rotate, logout, back, notice }: {
  roomId: string; roomRefresh: number; username: string; data: Dashboard; action: Action;
  view: View; go: (view: View) => void; rotate: () => void; logout: () => void; back: () => void; notice?: string;
}) {
  const { members, state, settings, play } = data;
  const token = restoreSession();
  const [gallerySessionChanged, setGallerySessionChanged] = useState(false);
  const galleryCache = useMemo(() => createGalleryCache((id, signal, variant) => fetch(apiUrl("/api/gallery/" + id +
    (variant === "thumbnail" ? "/thumbnail" : "")), {
    headers: {Authorization: "Bearer " + token, "X-Room-Id": roomId},
    cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(60_000)]),
  })), [roomId, token]);
  useEffect(() => {
    function checkSession() {
      if (restoreSession() !== token) {
        galleryCache.retain([]);
        setGallerySessionChanged(true);
      }
    }
    window.addEventListener("storage", checkSession);
    return () => {
      window.removeEventListener("storage", checkSession);
      galleryCache.retain([]);
    };
  }, [galleryCache, token]);
  const albumExpired = play?.finale?.album_open === false;
  useEffect(() => {
    if (albumExpired) galleryCache.retain([]);
  }, [galleryCache, albumExpired]);
  const self = members.find(p => p.id === data.me)!;
  const host = self.role === "host";
  const finale = play?.finale;
  const unpublished = awaitingPublication(finale);
  const refreshAction = useRef(action);
  refreshAction.current = action;
  const waiting = unpublished && (view === "dashboard" || view === "results" || view === "voting"
    || (view === "ceremony" && !host));
  useEffect(() => {
    if (!waiting || host) return;
    function refreshPublication() {
      if (!document.hidden) void refreshAction.current("me", undefined, "publication-refresh");
    }
    const timer = window.setInterval(refreshPublication, 8000);
    document.addEventListener("visibilitychange", refreshPublication);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshPublication);
    };
  }, [waiting, host]);
  const lobby = state === "lobby";
  const ready = members.length >= 4 && members.some(p => p.role === "moderator");
  const active = view === "album" || view === "results" || view === "ceremony" || view === "voting" ? "dashboard" : view === "sent" || view === "finalNotes" ? "notes" : (view === "assigned" || view === "secondReviews" || view === "compensation" || view === "bonus") ? "missions" : view;
  return <>
    {view === "dashboard" && <ChristmasConfetti timezone={settings.timezone} />}
    {view === "notes" && play && <Confetti />}
    <nav className="game-nav" aria-label={t("gameNav")}>
      {tabs.map(([target, label, path]) => <button key={target}
        aria-current={active === target ? "page" : undefined} disabled={target === "gallery" && !play} onClick={() => go(target)}>
        <svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round">
          <path d={path} />
        </svg>
        {t(label)}
      </button>)}
    </nav>
    <div className="flex justify-between gap-1">
      <LoadingButton actionKey="back" className="plain" onClick={back}>← {t("rooms")}</LoadingButton>
      <LoadingButton actionKey="me" className="plain" onClick={() => action("me")}>↻ {t("refresh")}</LoadingButton>
    </div>
    {waiting ? <section className="ceremony-waiting">
      <span className="ceremony-emblem" aria-hidden="true">🏆</span>
      <h1>{t("ceremonyTitle")}</h1>
      <p role="status">{t(host ? "ceremonyHostReady" : "ceremonyWaiting")}</p>
      {host && <button type="button" className="primary" onClick={() => go("ceremony")}>{t("ceremonyStart")}</button>}
      {finale?.album_open && <button type="button" className="ceremony-waiting-album" onClick={() => go("album")}>{t("album")}</button>}
    </section> : view === "profile" ? <>
      <h1>{t("profile")}</h1>
      <div className="match">
        <h2>{self.avatar} {self.nickname}</h2>
        <p>@{username}{self.role !== "player" && " · " + t(self.role)}</p>
      </div>
      <form key={"name:" + self.nickname} onSubmit={e => {
        e.preventDefault();
        action("nickname", {nickname: new FormData(e.currentTarget).get("nickname")});
      }}>
        <label>{t("displayName")}
          <input name="nickname" required maxLength={32} autoComplete="nickname" defaultValue={self.nickname} />
        </label>
        <LoadingButton actionKey="nickname">{t("saveName")}</LoadingButton>
      </form>
      <form onSubmit={e => {
        e.preventDefault();
        action("avatar", {avatar: new FormData(e.currentTarget).get("avatar")});
      }}>
        <AvatarPicker current={self.avatar} />
        <LoadingButton actionKey="avatar">{t("saveAvatar")}</LoadingButton>
      </form>
      <form key={"wishes:" + data.wishlist} onSubmit={e => {
        e.preventDefault();
        action("wishlist", {wishlist: new FormData(e.currentTarget).get("wishlist")});
      }}>
        <Wishes text={data.wishlist} />
        <div className="flex flex-wrap gap-2">
          <LoadingButton actionKey="wishlist">{t("save")}</LoadingButton>
          <LoadingButton actionKey="wishlist:clear" type="button" className="plain" onClick={e => {
            if (!data.wishlist) e.currentTarget.form?.reset();
            action("wishlist", {wishlist: ""}, "wishlist:clear");
          }}>
            {t("clearWishlist")}
          </LoadingButton>
        </div>
      </form>
      <h2>{t("accountSettings")}</h2>
      <button onClick={rotate}>{t("rotate")}</button>
      <LoadingButton actionKey="logout" className="plain" onClick={logout}>{t("exit")}</LoadingButton>
    </> : view === "results" || view === "album" || view === "ceremony" || view === "voting" ? <>
      <button className="plain self-start" onClick={() => go("dashboard")}>← {t("dashboard")}</button>
      {view === "voting" && play?.finale && (play.finale.standings
        ? <button className="primary" onClick={() => go("ceremony")}>{t("ceremonyTitle")} →</button>
        : <VotingPanel finale={play.finale} data={data} action={action} />)}
      {view === "results" && play?.finale?.standings && !unpublished &&
        <TrophyRoom standings={play.finale.standings} data={data} roomId={roomId} revision={roomRefresh}
          replay={() => go("ceremony")} />}
      {view === "ceremony" && play?.finale?.standings && (!unpublished || host) &&
        <Ceremony standings={play.finale.standings} members={members}
          finish={() => go(unpublished ? "dashboard" : "results")}
          publish={unpublished && host ? () => action("finale-publish") : undefined}
          publishError={unpublished ? notice : undefined} />}
      {view === "album" && play && !gallerySessionChanged && <Gallery play={play} roomId={roomId} action={action} cache={galleryCache} roomRefresh={roomRefresh}
        nickname={self.nickname} album timezone={settings.timezone} />}
    </> : view === "gallery" ? <>
      {play && !gallerySessionChanged && <Gallery play={play} roomId={roomId} action={action} cache={galleryCache} roomRefresh={roomRefresh}
        nickname={self.nickname} album={false} timezone={settings.timezone} />}
    </> : view !== "event" ? <>
      <Game key={play?.day} roomRefresh={roomRefresh} data={data} view={view} go={go} roomId={roomId} action={action} />
    </> : <>
        <h1>{t(play ? "event" : state)}</h1>
        {play?.finale?.voting && <button onClick={() => go("voting")}>{t("voting")} →</button>}
        {self.role === "host" && !play?.finale?.standings && <details className="panel">
          <summary>{t("finaleSchedule")}</summary>
          <form key={settings.vote_close_time + ":" + settings.reveal_time} onSubmit={event => {
            event.preventDefault();
            const fields = new FormData(event.currentTarget);
            action("finale-schedule", {vote_close_time: fields.get("vote_close_time") || null,
              reveal_time: fields.get("reveal_time")});
          }}>
            <label>{t("votingCloses")}<input name="vote_close_time" type="time" required
              disabled={Boolean(play?.finale && !play.finale.voting)}
              defaultValue={(settings.vote_close_time ?? settings.reveal_time).slice(0, 5)} /></label>
            <label>{t("reveal")}<input name="reveal_time" type="time" required
              defaultValue={settings.reveal_time.slice(0, 5)} /></label>
            <small>{settings.timezone}</small>
            <LoadingButton actionKey="finale-schedule">{t("save")}</LoadingButton>
          </form>
        </details>}
        {host && play && play.day > 0 && <details className="panel">
          <summary>{t("assignBonus")}</summary>
          <OfferForm key={roomRefresh} play={play} action={action} members={members} />
        </details>}
        {play && <Safety play={play} roomId={roomId} action={action} />}
        {state === "scheduled" && <p>{t("locked")}</p>}
        <Summary settings={settings} event />
        {data.invite && <>
          <strong>{t("roomCode")} · {data.invite}</strong>
          <LinkField label="link" url={location.origin + "/#invite=" + data.invite} />
        </>}
        <h2>{t("players")} · {members.length}</h2>
        <ul className="event-players" role="list">{members.map(p => <li key={p.id} className="panel">
          <span className="text-3xl" aria-hidden="true">{p.avatar}</span>
          <strong>{p.nickname}</strong>
          {(p.id === self.id || p.role !== "player") && <small>
            {[p.id === self.id && t("you"), p.role !== "player" && t(p.role)].filter(Boolean).join(" · ")}
          </small>}
          {lobby && self.role === "host" && p.role === "player" &&
            <LoadingButton actionKey={"nominate:" + p.id} onClick={() => action("nominate", {player_id: p.id}, "nominate:" + p.id)}>{t("nominate")}</LoadingButton>}
        </li>)}</ul>
        {lobby && self.role === "nominee" && <LoadingButton actionKey="accept" className="primary" onClick={() => action("accept")}>{t("accept")}</LoadingButton>}
        {lobby && self.role === "host" && <>
          {!ready && <small>{t("not_ready")}</small>}
          <ConfirmButton disabled={!ready} className="primary" label={t("draw")}
            consequence={t("confirmGameStart")} execute={() => action("draw")} />
        </>}
        <ScoringGuide days={settings.days} />
      </>
    }
  </>;
}
