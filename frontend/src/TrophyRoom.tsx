import {useEffect, useId, useMemo, useRef, useState} from "react";
import i18next from "i18next";
import type {Dashboard, Standing} from "./api";
import {awards, awardTitleKey} from "./awardPresentation";
import {Confetti} from "./Confetti";
import {Dialog} from "./Dialog";
import {ScoreHistory} from "./ScoreHistory";
import {trophyResults, type TrophyAward} from "./trophyResults";

const t = (key: string) => i18next.t(key);

const stats = ["notes", "assigned", "completed", "mean_rating", "declined", "rejected_by_friend",
  "committed_days", "unfinished", "missed", "favorites"] as const;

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

export function TrophyAwardDetails({award, name}: {award: TrophyAward; name: (id: string) => string}) {
  const format = new Intl.NumberFormat(i18next.language, {maximumFractionDigits: 2});
  return <div className="trophy-award-details">
    <p>{t((award.ranked ? "rankedCriterion_" : "criterion_") + award.id)}</p>
    <section>
      <h3>{t("ceremonyWinners")}</h3>
      {award.winners.length ? <ul className="trophy-award-list" role="list">
        {award.winners.map(({row, result}) => <li key={row.player}>
          <strong>{name(row.player)}</strong>
          {result ? <>
            <small>{format.format(result.metric)} · {t("ceremonyMetric_" + award.id)}</small>
            <small>{t("awardPointsGiven")} · {result.points > 0 ? "+" : ""}{format.format(result.points)}</small>
          </> : awards[award.id].slice(1).map(field => {
            const key = field as typeof stats[number] | "score";
            const value = row[key];
            return value == null ? null : <small key={key}>
              {t(key === "score" ? "score" : "stat_" + key)} · {format.format(value)}
            </small>;
          })}
        </li>)}
      </ul> : <p>{t("trophyWinnerUnavailable")}</p>}
    </section>
    {award.ranked && <section>
      <h3>{t("ceremonyNominees")}</h3>
      <ul className="trophy-nominee-list" role="list">
        {award.nominees.map(({row, result}) => <li key={row.player}>
          <span>{name(row.player)}</span>
          <small>#{format.format(result.rank)}{result.winner && " · " + t("awardWinner")}</small>
        </li>)}
      </ul>
    </section>}
  </div>;
}

export function TrophyRoom({standings, data, roomId, revision, replay}: {
  standings: Standing[]; data: Dashboard; roomId: string; revision: number; replay: () => void;
}) {
  const {members, me, settings} = data;
  const [chosen, choose] = useState<TrophyAward["id"]>();
  const [details, setDetails] = useState<string>();
  const [auditOpen, setAuditOpen] = useState(false);
  const [celebrate, setCelebrate] = useState(false);
  const {podium, personal, positive, jokes} = useMemo(() => trophyResults(standings, me), [standings, me]);
  const players = useMemo(() => new Map(members.map(member => [member.id, member])), [members]);
  const activeAward = [...positive, ...jokes].find(award => award.id === chosen);
  const detailRow = standings.find(row => row.player === details);
  const giver = standings.find(row => row.recipient === me);
  const format = new Intl.NumberFormat(i18next.language, {maximumFractionDigits: 2});
  const name = (id: string | null) => {
    const player = id ? players.get(id) : undefined;
    return player ? player.avatar + " " + player.nickname : t("unavailableMatch");
  };
  const playerLabel = (id: string) => name(id) + (id === me ? " · " + t("you") : "");

  useEffect(() => {
    const key = `reveal:${roomId}:${me}`;
    try {
      if (localStorage.getItem(key)) return;
      localStorage.setItem(key, "seen");
    } catch { return; }
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    setCelebrate(true);
  }, [roomId, me]);

  function tile(award: TrophyAward, own = false) {
    const earned = own ? award.winners.find(entry => entry.row.player === me)?.result : undefined;
    const summary = own
      ? earned ? `${earned.points > 0 ? "+" : ""}${format.format(earned.points)} ${t("points")}` : t("awardWinner")
      : award.winners.length ? i18next.t("trophyWinnerCount", {count: award.winners.length}) : t("trophyWinnerUnavailable");
    return <button type="button" key={award.id} className={`award-tile ${award.palette}`} aria-haspopup="dialog"
      onClick={() => choose(award.id)}>
      <span aria-hidden="true">{awards[award.id][0]}</span>
      <strong>{t(awardTitleKey(award.id, award.ranked))}</strong>
      <small>{summary}</small>
    </button>;
  }

  return <section className="trophy-room">
    <div className="trophy-heading">
      <span className="trophy-emblem" aria-hidden="true">🏆</span>
      <h1>{t("trophyRoom")}</h1>
      <p>{t("yourGiver")} · <strong>{name(giver?.player ?? null)}</strong></p>
      <div className="trophy-actions">
        <button type="button" className="primary" onClick={replay}>{t("ceremonyReplay")}</button>
        <button type="button" aria-haspopup="dialog" onClick={() => setAuditOpen(true)}>{t("scoreHistory")}</button>
      </div>
    </div>
    {celebrate && <Confetti />}
    {podium.length > 0 && <section className="trophy-section">
      <h2>{t("trophyPodium")}</h2>
      <ol className="trophy-podium" role="list">
        {podium.map(([rank, rows]) => <li key={rank} data-place={rank}>
          <strong className="trophy-place" aria-label={i18next.t("trophyPlace", {rank})}>#{format.format(rank)}</strong>
          <ul role="list">
            {rows.map(row => <li key={row.player}>
              <strong>{playerLabel(row.player)}</strong>
              <small>{format.format(row.score)} {t("points")}</small>
            </li>)}
          </ul>
        </li>)}
      </ol>
    </section>}
    <section className="trophy-section">
      <h2>{t("trophyCollection")}</h2>
      {personal.length ? <div className="awards-grid">{personal.map(award => tile(award, true))}</div>
        : <p>{t("trophyCollectionEmpty")}</p>}
    </section>
    <section className="trophy-section trophy-award-showcase award-gold">
      <h2>{t("trophyPositive")}</h2>
      {positive.length ? <div className="awards-grid">{positive.map(award => tile(award))}</div>
        : <p>{t("trophyShowcaseEmpty")}</p>}
    </section>
    {jokes.length > 0 && <section className="trophy-section trophy-award-showcase award-blue">
      <h2>{t("ceremonyJokes")}</h2>
      <div className="awards-grid">{jokes.map(award => tile(award))}</div>
    </section>}
    <section className="trophy-section">
      <h2>{t("leaderboard")}</h2>
      <ol className="trophy-leaderboard" role="list">
        {standings.map(row => <li key={row.player}>
          <span>#{format.format(row.rank)}</span>
          <div><strong>{playerLabel(row.player)}</strong>
            <small>{t("gaveTo")} · {name(row.recipient)}</small>
            <button type="button" className="plain" aria-haspopup="dialog"
              onClick={() => setDetails(row.player)}>{t("detailsInfo")}</button>
          </div>
          <strong>{format.format(row.score)} {t("points")}</strong>
        </li>)}
      </ol>
      {standings.some(row => !row.recipient) && <small>{t("awardSuspension")}</small>}
    </section>
    {detailRow && <Dialog className="trophy-detail" title={name(detailRow.player)} close={() => setDetails(undefined)}>
      <dl>{stats.map(key => <div key={key}><dt>{t("stat_" + key)}</dt>
        <dd>{detailRow[key] == null ? "—" : format.format(detailRow[key])}</dd>
      </div>)}</dl>
    </Dialog>}
    {activeAward && <Dialog className={`award-dialog ${activeAward.palette}`}
      titleAction={<EligibilityInfo ranked={activeAward.ranked} />}
      title={awards[activeAward.id][0] + " " + t(awardTitleKey(activeAward.id, activeAward.ranked))}
      close={() => choose(undefined)}>
      <TrophyAwardDetails award={activeAward} name={name} />
    </Dialog>}
    {auditOpen && <ScoreHistory roomId={roomId} timezone={settings.timezone} members={members}
      me={me} revision={revision} close={() => setAuditOpen(false)} />}
  </section>;
}
