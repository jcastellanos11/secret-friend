import { LoadingButton } from "./Spinner";
import { Confetti } from "./Confetti";
import { useEffect, useId, useRef, useState } from "react";
import { Dialog } from "./Dialog";
import i18next from "i18next";
import type { AwardNomination, Dashboard, Finale, Standing } from "./api";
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
  joker: ["😂"], loved: ["❤️"], generous: ["🎁"], abandoned: ["🏝️"], custom_creative: ["🎨"],
  salty: ["🧂"], dry: ["🌵"], puker: ["🤮"], cruel: ["🌶️"],
} as const;

const humorousAwards = new Set([
  "ghost", "lazy", "sleepy", "busted", "chicken", "procrastinator", "judge", "too_far",
]);

function awardPalette(id: string, result?: AwardNomination) {
  return (result ? result.kind === "joke" : humorousAwards.has(id)) ? "award-blue" : "award-gold";
}

function EligibilityInfo({ranked}: {ranked: boolean}) {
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
    <span id={id} role="tooltip" hidden={!open} className="award-popover">{t(ranked ? "awardRankedEligibility" : "awardEligibility")}</span>
  </span>;
}

export function VotingPanel({finale, data, action}: {finale: Finale; data: Dashboard; action: Action}) {
  const {ballot, voting, voting_closes} = finale;
  const candidates = data.members.filter(person => person.id !== data.me);
  const options = candidates.map(person =>
    <option key={person.id} value={person.id}>{person.avatar} {person.nickname}</option>);
  const choice = (id: string | null, empty: string) => candidates.find(person => person.id === id)?.nickname ?? t(empty);
  return <section className="panel finale-voting">
    <span aria-hidden="true" className="text-3xl">✦ 🔮 ✦</span>
    <h1>{t("voting")}</h1>
    <p>{t(voting ? "privateVotes" : "votingEnded")}</p>
    <strong>{t("votingCloses")} · {localTime(voting_closes, data.settings.timezone)} · {data.settings.timezone}</strong>
    {ballot && <div className="saved-ballot">
      <strong>{t("voteSaved")}</strong>
      {finale.can_guess && <span>{t("guess")} · {choice(ballot.guess, "unknown")}</span>}
      <span>{t("favoriteVote")} · {choice(ballot.favorite, "abstain")}</span>
    </div>}
    {voting && <form key={ballot ? JSON.stringify(ballot) : "new"} onSubmit={event => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      action("vote", {guess: fields.get("guess") || null, favorite: fields.get("favorite") || null});
    }}>
      {finale.can_guess ? <label>{t("guess")}
        <select name="guess" defaultValue={ballot?.guess ?? ""}>
          <option value="">{t("unknown")}</option>{options}
        </select>
      </label> : <p>{t("guessSuspended")}</p>}
      <label>{t("favoriteVote")}
        <select name="favorite" defaultValue={ballot?.favorite ?? ""}>
          <option value="">{t("abstain")}</option>{options}
        </select>
      </label>
      <LoadingButton actionKey="vote" className="primary">{t(ballot ? "editVote" : "saveVote")}</LoadingButton>
    </form>}
  </section>;
}

export function FinalePanel({finale, data, roomId}: {
  finale: Finale; data: Dashboard; roomId: string;
}) {
  const {members, me} = data;
  const {standings} = finale;
  const [chosen, choose] = useState<{id: keyof typeof awards; row: Standing; result?: AwardNomination}>();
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
        {(row.award_results?.length
          ? row.award_results.map(result => ({id: result.category, result}))
          : row.awards.map(id => ({id, result: undefined}))).map(({id, result}) => {
          const meta = awards[id as keyof typeof awards];
          if (!meta) return null;
          return <button className={`award-tile ${awardPalette(id, result)}`} key={id} aria-haspopup="dialog"
            onClick={() => choose({id: id as keyof typeof awards, row, result})}>
            <span aria-hidden="true">{meta[0]}</span>{t((result && (id === "favorite" || id === "brave") ? "rankedAward_" : "award_") + id)}
            {result && <small>{result.winner ? result.points ? "+" + result.points + " " + t("points") : t("awardWinner")
              : i18next.t("awardNominee", {rank: result.rank})}</small>}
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
    {chosen && <Dialog className={`award-dialog ${awardPalette(chosen.id, chosen.result)}`} titleAction={<EligibilityInfo ranked={Boolean(chosen.result)} />}
      title={awards[chosen.id][0] + " " + t((chosen.result && (chosen.id === "favorite" || chosen.id === "brave") ? "rankedAward_" : "award_") + chosen.id)} close={() => choose(undefined)}>
      <p>{t((chosen.result ? "rankedCriterion_" : "criterion_") + chosen.id)}</p>
      <p className="mt-3 font-bold">{name(chosen.row.player)}</p>
      {chosen.result && <dl>
        <div><dt>{t("awardPlace")}</dt><dd>#{chosen.result.rank}</dd></div>
        <div><dt>{t("awardMetric")}</dt><dd>{chosen.result.metric.toLocaleString(i18next.language, {maximumFractionDigits: 2})}</dd></div>
        <div><dt>{t("points")}</dt><dd>{chosen.result.points ? "+" : ""}{chosen.result.points}</dd></div>
      </dl>}
      {!chosen.result && awards[chosen.id].length > 1 && <dl>{awards[chosen.id].slice(1).map(field => {
        const key = field as typeof stats[number] | "score";
        return <div key={key}><dt>{t(key === "score" ? "score" : "stat_" + key)}</dt>
          <dd>{chosen.row[key]?.toLocaleString(i18next.language, {maximumFractionDigits: 2}) ?? "—"}</dd>
        </div>;
      })}</dl>}
    </Dialog>}
    {standings.some(p => !p.recipient) && <small>{t("awardSuspension")}</small>}
  </section>;
}
