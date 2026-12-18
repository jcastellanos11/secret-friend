import { useState } from "react";
import i18next from "i18next";
import type { Dashboard, Settings } from "./api";

const t = (key: string) => i18next.t(key);
const avatars = ["🦊", "🐼", "🐸", "🐙", "🦉", "🐯", "🐳", "🐝"];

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
    <fieldset>
      <legend>{t("avatar")}</legend>
      <div className="grid grid-cols-4 gap-2">
        {avatars.map((icon, i) => <label className="avatar" key={icon}>
          <input className="sr-only" type="radio" name="avatar" value={icon} defaultChecked={!i} />
          <span>{icon}</span>
        </label>)}
      </div>
    </fieldset>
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
      <label>{t("vote")}<input name="vote_time" type="time" defaultValue="18:00" required /></label>
      <label>{t("reveal")}<input name="reveal_time" type="time" defaultValue="20:00" required /></label>
    </div>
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

export function Summary({ settings: s }: { settings: Settings }) {
  const rows = [
    ["start", s.start_date + " · 00:00"], ["timezone", s.timezone],
    ["days", s.days], ["capacity", s.capacity],
    ["vote", s.vote_time.slice(0, 5)], ["reveal", s.reveal_time.slice(0, 5)],
    ["gifts", s.currency ? `${s.minimum} – ${s.maximum} ${s.currency}` : t("off")],
  ] as const;
  return <dl>{rows.map(([key, value]) =>
    <div key={key}><dt>{t(key)}</dt><dd>{value}</dd></div>
  )}</dl>;
}

export function Room({ data, action }: {
  data: Dashboard; action: (path: string, body?: object) => void;
}) {
  const { members, recipient, state, settings } = data;
  const self = members.find(p => p.id === data.me)!;
  const lobby = state === "lobby";
  const ready = members.length >= 4 && members.some(p => p.role === "moderator");
  return <>
    <h1>{t(state)}</h1>
    {recipient && <section className="match">
      <span className="text-6xl">{recipient.avatar}</span>
      <h2>{recipient.nickname}</h2>
      <p className="whitespace-pre-wrap">{recipient.wishlist}</p>
    </section>}
    {state === "scheduled" && <p>{t("locked")}</p>}
    <Summary settings={settings} />
    {data.invite && <>
      <strong>{t("roomCode")} · {data.invite}</strong>
      <LinkField label="link" url={location.origin + "/#invite=" + data.invite} />
    </>}
    <div className="flex justify-between items-center gap-2">
      <h2>{t("players")} · {members.length}/{settings.capacity}</h2>
      <button type="button" onClick={() => action("me")}>{t("refresh")}</button>
    </div>
    <ul>{members.map(p => <li key={p.id}>
      <span className="text-2xl">{p.avatar}</span>
      <div className="flex-1 min-w-0">
        <strong>{p.nickname}</strong>{p.id === self.id && " · " + t("you")}
        {p.role !== "player" && <small>{t(p.role)}</small>}
      </div>
      <div className="flex max-w-1/2 flex-col gap-2">
      {lobby && self.role === "host" && p.role === "player" &&
        <button onClick={() => action("nominate", {player_id: p.id})}>{t("nominate")}</button>}
      </div>
    </li>)}</ul>
    {lobby && self.role === "nominee" && <button className="primary" onClick={() => action("accept")}>{t("accept")}</button>}
    {lobby && self.role === "host" && <>
      {!ready && <small>{t("not_ready")}</small>}
      <button disabled={!ready} className="primary" onClick={() => {
        if (confirm(t("confirm"))) action("draw");
      }}>{t("draw")}</button>
    </>}
    {state !== "active" && <form onSubmit={e => {
      e.preventDefault();
      action("wishlist", {wishlist: new FormData(e.currentTarget).get("wishlist")});
    }}>
      <Wishes text={data.wishlist} />
      <button>{t("save")}</button>
    </form>}
  </>;
}
