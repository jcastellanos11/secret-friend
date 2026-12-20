import { Notifications } from "./Notifications";
import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import i18next from "i18next";
import {
  checkPassword, destination, invitation, request, restoreSession, storeSession,
  type Account, type Credentials, type Dashboard, type Intent, type Settings,
} from "./api";
import { Configuration, LinkField, PasswordFields, Profile, Room, Summary } from "./Room";
import type { View } from "./Game";
import { resources } from "./messages";
import "./style.css";

type Page = "home" | "login" | "register" | "recover" | "setup" | "rotate" | "backup"
  | "rooms" | "room" | "join" | "create";
type Preview = Settings & {can_join: boolean; code: string};

const fragment = location.hash;
if (fragment) history.replaceState(null, "", location.pathname);
window.addEventListener("hashchange", () => {
  if (location.hash.startsWith("#invite=")) location.reload();
});
window.addEventListener("storage", e => {
  if (e.key === "session" && !sessionStorage.session) location.reload();
});
await i18next.init({ resources, lng: localStorage.getItem("language") || "en", fallbackLng: "en" });

function App() {
  const [language, setLanguage] = useState(i18next.language);
  const t = (key: string) => i18next.t(key);
  const [page, setPage] = useState<Page>(restoreSession() ? "rooms" : "home");
  const [account, setAccount] = useState<Account>();
  const [intent, setIntent] = useState<Intent>(null);
  const [code, setCode] = useState("");
  const [preview, setPreview] = useState<Preview>();
  const [roomId, setRoomId] = useState("");
  const [view, setView] = useState<View>("dashboard");
  const [roomRefresh, setRoomRefresh] = useState(0);
  const [data, setData] = useState<Dashboard>();
  const [backup, setBackup] = useState("");
  const [busy, setBusy] = useState(true);
  const [message, setMessage] = useState("");

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = i18next.t("home");
  }, [language]);

  function navigate(next: Page) {
    setMessage("");
    setPage(next);
  }

  function clearSession() {
    storeSession();
    setAccount(undefined);
    setData(undefined);
    setBackup("");
    setPreview(undefined);
    setCode("");
    setIntent(null);
    navigate("home");
  }

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try { await work(); }
    catch (err) {
      const key = err instanceof Error ? err.message : "";
      if (key === "unauthorized") clearSession();
      setMessage(Object.hasOwn(resources.en.translation, key) ? key : "unavailable");
    } finally { setBusy(false); }
  }

  async function openRoom(id: string, target?: View) {
    setRoomRefresh(value => value + 1);
    const room = await request<Dashboard>("me", undefined, restoreSession(), id);
    if (target) go(target);
    else if (page !== "room" || id !== roomId) setView(room.play ? "dashboard" : "event");
    setData(room);
    setRoomId(id);
    navigate("room");
  }

  async function resume(ordinaryLogin = false, pending = intent) {
    const user = await request<Account>("account", undefined, restoreSession());
    setAccount(user);
    if (user.needs_password) return navigate("setup");
    const target = destination(pending, ordinaryLogin, user.rooms);
    setIntent(null);
    if (target === "room") await openRoom(user.rooms[0].room_id);
    else navigate(target);
  }

  async function showInvite(input: string) {
    const invite = invitation(input);
    if (invite.length === 6) setCode(invite);
    const details = await request<Preview>("preview", {invite});
    setCode(details.code);
    setPreview(details);
  }

  useEffect(() => {
    void run(async () => {
      const joining = fragment.startsWith("#invite=");
      if (restoreSession()) {
        try { await resume(false, joining ? "join" : null); }
        catch (err) {
          if (!joining || !(err instanceof Error) || err.message !== "unauthorized") throw err;
          clearSession();
        }
      }
      if (joining) {
        setIntent("join");
        if (!restoreSession()) navigate("join");
        await showInvite(fragment);
      }
    });
  }, []);

  function start(next: "join" | "create") {
    setPreview(undefined);
    setCode("");
    setIntent(account ? null : next);
    navigate(account || next === "join" ? next : "login");
  }

  function back() {
    setIntent(null);
    setPreview(undefined);
    setCode("");
    if (account) void run(() => resume(false, null));
    else if (restoreSession()) void run(() => resume(false, null));
    else navigate("home");
  }

  function enter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    void run(async () => {
      const { username, password, confirmation, nickname, avatar, wishlist, days, capacity,
        timezone, start_date, vote_time, reveal_time, minimum, maximum, currency } = form;
      if (page === "join" && !preview) return showInvite(code);
      if (page === "join" && !account) return navigate("login");
      if (page === "join" && member) return openRoom(member.room_id);
      if (page === "join" || page === "create") {
        const settings = {days: Number(days), capacity: Number(capacity), timezone, start_date,
          vote_time, reveal_time, teasing: form.teasing === "on", minimum, maximum, currency: currency?.toUpperCase()};
        const profile = {nickname, avatar, wishlist};
        const result = await request<{room_id: string}>(page === "join" ? "join" : "rooms",
          page === "join" ? {...profile, invite: code} : {...profile, settings}, restoreSession());
        await openRoom(result.room_id);
        return;
      }
      if (page === "rotate") {
        const result = await request<{recovery: string}>("recovery-code", {password}, restoreSession());
        setBackup(result.recovery);
        navigate("backup");
        return;
      }
      if (page !== "login") checkPassword(password, confirmation);
      const setup = page === "setup";
      const keys = await request<Credentials>(setup ? "setup-password" : page,
        {username, password, confirmation, code: form.recovery?.trim()}, setup ? restoreSession() : undefined);
      storeSession(keys.session);
      if (keys.recovery) {
        setBackup(keys.recovery);
        navigate("backup");
      } else await resume(true);
    });
  }

  function action(path: string, body = {}) {
    void run(async () => {
      if (path !== "me") await request(path, body, restoreSession(), roomId);
      await openRoom(roomId);
      if (path === "wishlist" || path === "avatar" || path === "nickname") setMessage("updated");
      if (path === "vote") setMessage("voteSaved");
      if (path === "meeting") setMessage("photoAdded");
      if (path === "reports") setMessage("reported");
    });
  }

  // Refresh at server-provided boundaries. Only the API decides which phase is open.
  useEffect(() => {
    const play = data?.play;
    if (page !== "room" || busy || !play) return;
    const final = play.finale;
    const boundary = !final ? play.cutoff : final.voting ? final.reveal :
      final.can_upload ? final.upload_until : final.album_open ? final.expires : null;
    if (!boundary) return;
    const delay = Date.parse(boundary) - Date.now();
    if (delay <= 0) return;
    const timer = window.setTimeout(() => action("me"), Math.min(delay + 500, 2_147_483_647));
    return () => window.clearTimeout(timer);
  }, [page, data, busy]);

  const member = account?.rooms.find(r => r.code === code);
  const actions = <>
    <button className="primary" onClick={() => start("join")}>{t("join")}</button>
    <button onClick={() => start("create")}>{t("create")}</button>
  </>;

  function go(next: View) {
    setMessage("");
    setView(next);
    window.scrollTo(0, 0);
  }

  function logout() {
    void run(async () => {
      await request("logout", {}, restoreSession());
      clearSession();
    });
  }

  const notificationToken = account && restoreSession();
  const self = page === "room" && data?.members.find(p => p.id === data.me);
  return <main className={self ? "game-shell" : undefined}>
    <header>
      <strong><span aria-hidden="true">✦ </span>{t("home")}</strong>
      <div role="group" aria-label={t("language")}>
        {Object.keys(resources).map(lang => <button key={lang} lang={lang}
          aria-pressed={language === lang} onClick={async () => {
            await i18next.changeLanguage(lang);
            localStorage.setItem("language", lang);
            setLanguage(lang);
          }}>{lang.toUpperCase()}</button>)}
      </div>
      {notificationToken && page !== "setup" && page !== "backup" &&
        <Notifications key={notificationToken} token={notificationToken}
          navigate={(id, target) => void run(() => openRoom(id, target))} />}
      {self ? <button className="profile-button" disabled={busy} aria-label={t("profile")}
        title={t("profile")} aria-pressed={view === "profile"} onClick={() => go("profile")}>
        {self.avatar}
      </button> : page !== "backup" && page !== "login" && (account ?
        <button disabled={busy} onClick={logout}>{t("exit")}</button> :
        <button disabled={busy} onClick={() => navigate("login")}>{t("login")}</button>)}
    </header>
    <fieldset className="card" disabled={busy} aria-busy={busy}>
      {page === "home" ? <>
        <svg aria-hidden="true" viewBox="0 0 260 144" className="w-60 mx-auto">
          <ellipse cx="130" cy="132" rx="89" ry="7" fill="#e4ebe3"/>
          <g transform="rotate(-7 130 72)">
            <path d="M55 57L130 6l75 51v68H55z" fill="#cf563d"/>
            <rect x="73" y="22" width="114" height="90" rx="9" fill="#fff3cf" stroke="#dfa650" strokeWidth="2"/>
            <path d="M130 78C84 51 118 29 130 48C142 29 176 51 130 78" fill="#e7634a"/>
            <path d="M55 56l75 42 75-42v69H55z" fill="#fa987a"/>
            <path d="M55 125l75-46 75 46" fill="#f77b5e"/>
          </g>
          <path fill="#daa22a" d="M32 24l5 13 13 5-13 5-5 13-5-13-13-5 13-5zm191 42 5 14 14 5-14 5-5 14-5-14-14-5 14-5z"/>
        </svg>
        <h1 className="text-center">{t("welcome")}</h1>
        <p className="text-center mb-2">{t("intro")}</p>
        {actions}
      </> : page === "rooms" ? <>
        <h1>{t("rooms")}</h1>
        {account ? <>
          <strong>{account.username}</strong>
          {!account.rooms.length && <p>{t("empty")}</p>}
          {account.rooms.map(room => <button key={room.room_id} className="text-left"
            onClick={() => void run(() => openRoom(room.room_id))}>
            <span className="tracking-widest">{room.code}</span> · {room.nickname}
            <small>{t("start")} · {room.start_date}</small>
          </button>)}
          {actions}
          <button className="plain" onClick={() => navigate("rotate")}>{t("rotate")}</button>
        </> : <button onClick={back}>{t("refresh")}</button>}
      </> : page === "room" && data ? <>
        <Room roomId={roomId} key={roomId} roomRefresh={roomRefresh} data={data} action={action} view={view} go={go}
          username={account!.username} rotate={() => navigate("rotate")} logout={logout} back={back} />
      </> : page === "backup" ? <>
        <h1>{t("backup")}</h1>
        <p>{t("backupHelp")}</p>
        <LinkField label="recovery" url={backup} />
        <button className="primary" onClick={() => void run(async () => {
          await resume(!account);
          setBackup("");
        })}>{t("saved")}</button>
      </> : <>
        {page !== "setup" && <button className="plain self-start" onClick={back}>← {t("back")}</button>}
        {intent && page !== intent && <strong>{t(intent)} {code}</strong>}
        <h1>{t(page)}</h1>
        {page === "join" ? <>
          <form onSubmit={enter}>
            <label>{t("enterCode")}
              <input required autoComplete="off" value={code} onChange={e => {
                setCode(e.target.value);
                setPreview(undefined);
              }} />
            </label>
            {!preview ? <button className="primary">{t("preview")}</button> : <>
              <Summary settings={preview} />
              {member ? <button type="button" className="primary"
                onClick={() => void run(() => openRoom(member.room_id))}>{t("open")}</button>
              : !account ? <>
                {!preview.can_join && <p>{t("loginOnly")}</p>}
                <button type="button" className="primary" onClick={() => navigate("login")}>{t("login")}</button>
                {preview.can_join && <button type="button" onClick={() => navigate("register")}>{t("register")}</button>}
              </> : preview.can_join ? <>
                <Profile username={account.username} />
                <button className="primary">{t("join")}</button>
              </> : <p>{t("closed")}</p>}
            </>}
          </form>
        </> : page === "create" && account ? <form onSubmit={enter}>
          <Configuration />
          <Profile username={account.username} />
          <button className="primary">{t("create")}</button>
        </form> : <>
          <form key={page} onSubmit={enter}>
            {account ? <strong>{account.username}</strong> :
              <label>{t("username")}<input name="username" required maxLength={48} autoComplete="username" /></label>}
            {page === "recover" && <label>{t("recovery")}
              <input type="password" name="recovery" required autoComplete="off" />
            </label>}
            {page === "rotate" && <p>{t("rotateHelp")}</p>}
            <PasswordFields login={page === "login" || page === "rotate"} />
            <button className="primary">{t(page)}</button>
          </form>
          {page === "login" && <>
            <button onClick={() => navigate("register")}>{t("register")}</button>
            <button className="plain" onClick={() => navigate("recover")}>{t("forgot")}</button>
          </>}
          {(page === "register" || page === "recover") &&
            <button onClick={() => navigate("login")}>{t("login")}</button>}
        </>}
      </>}
      {message && <p className="notice" role="alert">{t(message)}</p>}
    </fieldset>
  </main>;
}

createRoot(document.getElementById("root")!).render(<App />);
