import { useConfirmation } from "./Confirmation";
import { Confetti } from "./Confetti";
import { useEffect, useId, useRef, useState } from "react";
import { Dialog } from "./Dialog";
import i18next from "i18next";
import type { Dashboard, Finale, Standing } from "./api";
import type { Action } from "./Safety";

const t = (key: string) => i18next.t(key);
export const localTime = (iso: string, timeZone: string) =>
  new Date(iso).toLocaleString(i18next.language, {timeZone, dateStyle: "medium", timeStyle: "short"});

const stats = ["notes", "assigned", "completed", "mean_rating", "declined", "rejected_by_friend",
  "committed_days", "unfinished", "missed", "favorites"] as const;

const awards = {
  golden: ["🏆", "score"], favorite: ["💖", "favorites"], brave: ["🦁", "declined", "completed"],
  committed: ["📅", "committed_days"], disguise: ["🎭"], coolest: ["😎", "completed"],
  creative: ["🎨", "mean_rating"], sweetest: ["🍬", "notes"], solver: ["🔍"],
  ghost: ["👻", "notes"], lazy: ["🐼", "completed"], sleepy: ["😴", "assigned"],
  busted: ["💡"], chicken: ["🐔", "declined"], procrastinator: ["⏳", "unfinished"],
  judge: ["⚖️", "missed"], too_far: ["🌶️", "rejected_by_friend"],
} as const;

const humorousAwards = new Set([
  "ghost", "lazy", "sleepy", "busted", "chicken", "procrastinator", "judge", "too_far",
]);

function awardPalette(id: string) {
  return humorousAwards.has(id) ? "award-blue" : "award-gold";
}

function EligibilityInfo() {
  const [open, setOpen] = useState(false);
  const anchor = useRef<HTMLSpanElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    function dismissOutside(event: PointerEvent) {
      if (event.target instanceof Node && !anchor.current?.contains(event.target)) setOpen(false);
    }
    function dismissOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setOpen(false);
      }
    }
    document.addEventListener("pointerdown", dismissOutside);
    document.addEventListener("keydown", dismissOnEscape, true);
    return () => {
      document.removeEventListener("pointerdown", dismissOutside);
      document.removeEventListener("keydown", dismissOnEscape, true);
    };
  }, [open]);

  return <span className="award-info" ref={anchor}
    onPointerEnter={event => { if (event.pointerType === "mouse") setOpen(true); }}
    onPointerLeave={event => { if (event.pointerType === "mouse") setOpen(false); }}>
    <button type="button" aria-label={t("eligibilityInfo")} aria-expanded={open}
      aria-controls={id} aria-describedby={open ? id : undefined}
      onFocus={event => { if (event.currentTarget.matches(":focus-visible")) setOpen(true); }}
      onBlur={() => setOpen(false)} onClick={() => setOpen(true)}>ⓘ</button>
    <span id={id} role="tooltip" hidden={!open} className="award-popover">{t("awardEligibility")}</span>
  </span>;
}

export function FinalePanel({finale, data, action, roomId}: {
  finale: Finale; data: Dashboard; roomId: string; action: Action;
}) {
  const {members, me, settings} = data;
  const {ballot, standings} = finale;
  const voteConfirmation = useConfirmation();
  const [chosen, choose] = useState<{id: keyof typeof awards; row: Standing}>();
  const [details, setDetails] = useState<Standing>();
  const [celebrate, setCelebrate] = useState(false);
  const revealed = standings !== null;
  useEffect(() => {
    if (!revealed) return;
    const key = `reveal:${roomId}:${me}`;
    try {
      if (localStorage.getItem(key)) return;
      localStorage.setItem(key, "seen");
    } catch { return; }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setCelebrate(true);
  }, [revealed, roomId, me]);
  const candidates = members.filter(p => p.id !== me).map(p =>
    <option key={p.id} value={p.id}>{p.avatar} {p.nickname}</option>);
  if (finale.voting) return <><form className="panel" onSubmit={e => {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    const choices = {guess: fields.get("guess") || null, favorite: fields.get("favorite") || null};
    voteConfirmation.ask({
      label: t(ballot ? "editVote" : "saveVote"),
      consequence: t("confirmFinalGuess"),
      execute: () => action("vote", choices),
    });
  }}>
    <h2>✉ {t("voting")}</h2>
    <p>{t("privateVotes")}</p>
    <strong>{t("until")} · {localTime(finale.reveal, settings.timezone)} · {settings.timezone}</strong>
    {finale.can_guess ? <label>{t("guess")}
      <select name="guess" defaultValue={ballot?.guess ?? ""}>
        <option value="">{t("unknown")}</option>{candidates}
      </select>
    </label> : <p>{t("guessSuspended")}</p>}
    <label>{t("favoriteVote")}
      <select name="favorite" defaultValue={ballot?.favorite ?? ""}>
        <option value="">{t("abstain")}</option>{candidates}
      </select>
    </label>
    <button aria-haspopup="dialog" className="primary">{t(ballot ? "editVote" : "saveVote")}</button>
  </form>{voteConfirmation.dialog}</>;

  if (!standings) return null;
  const name = (id: string | null) => {
    const person = members.find(p => p.id === id);
    return person ? person.avatar + " " + person.nickname : t("unavailableMatch");
  };
  const giver = standings.find(p => p.recipient === me);
  return <section className="grid gap-3">
    <div className="match">
      <div aria-hidden="true" className="text-3xl">✦ 🏆 ✦</div>
      <h2>{t("results")}</h2>
      <small>{t("yourGiver")}</small>
      <strong className="text-xl">{name(giver?.player ?? null)}</strong>
    </div>
    <h2>{t("leaderboard")}</h2>
    {celebrate && <Confetti />}
    {standings.map(row => <article key={row.player} className="panel">
      <h3 className="font-bold">#{row.rank} · {name(row.player)} {row.player === me && " · " + t("you")}
        <span className="float-right ml-2">{row.score} {t("points")}</span>
      </h3>
      <small>{t("gaveTo")} · {name(row.recipient)}</small>
      <div className="awards-grid">
        {row.awards.map(id => {
          const meta = awards[id as keyof typeof awards];
          if (!meta) return null;
          return <button className={`award-tile ${awardPalette(id)}`} key={id} aria-haspopup="dialog"
            onClick={() => choose({id: id as keyof typeof awards, row})}>
            <span aria-hidden="true">{meta[0]}</span>{t("award_" + id)}
          </button>;
        })}
      </div>
      <button className="plain self-start" aria-haspopup="dialog" onClick={() => setDetails(row)}>{t("detailsInfo")}</button>
    </article>)}
    {details && <Dialog title={name(details.player)} close={() => setDetails(undefined)}>
      <dl>{stats.map(key => <div key={key}><dt>{t("stat_" + key)}</dt>
        <dd>{details[key]?.toLocaleString(i18next.language, {maximumFractionDigits: 2}) ?? "—"}</dd>
      </div>)}</dl>
    </Dialog>}
    {chosen && <Dialog className={`award-dialog ${awardPalette(chosen.id)}`} titleAction={<EligibilityInfo />}
      title={awards[chosen.id][0] + " " + t("award_" + chosen.id)} close={() => choose(undefined)}>
      <p>{t("criterion_" + chosen.id)}</p>
      <p className="mt-3 font-bold">{name(chosen.row.player)}</p>
      {awards[chosen.id].length > 1 && <dl>{awards[chosen.id].slice(1).map(field => {
        const key = field as typeof stats[number] | "score";
        return <div key={key}><dt>{t(key === "score" ? "score" : "stat_" + key)}</dt>
          <dd>{chosen.row[key]?.toLocaleString(i18next.language, {maximumFractionDigits: 2}) ?? "—"}</dd>
        </div>;
      })}</dl>}
    </Dialog>}
    {standings.some(p => !p.recipient) && <small>{t("awardSuspension")}</small>}
  </section>;
}
