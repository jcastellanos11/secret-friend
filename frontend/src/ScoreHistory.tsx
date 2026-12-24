import { useEffect, useState } from "react";
import i18next from "i18next";
import { request, restoreSession, type Dashboard } from "./api";
import { Dialog } from "./Dialog";
import { LoadingStatus, useSlowRequest } from "./Spinner";

type Entry = {day: number; action: string; amount: number; created_at: string; award?: string};
type History = {earned: number; penalties: number; score: number; entries: Entry[]};
const t = (key: string) => i18next.t(key);

export function ScoreHistory({roomId, timezone, members, me, revision, close}: {
  roomId: string; timezone: string; members: Dashboard["members"]; me: string; revision: number; close: () => void;
}) {
  const [player, setPlayer] = useState(me);
  const [history, setHistory] = useState<History>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const slow = useSlowRequest(loading);
  const host = members.some(member => member.id === me && member.role === "host");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(false);
    const path = player === me ? "score-history" : "score-history?player_id=" + encodeURIComponent(player);
    request<History>(path, undefined, restoreSession(), roomId).then(
      result => { if (active) setHistory(result); },
      () => { if (active) setError(true); },
    ).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [roomId, player, me, revision]);

  const amounts = new Intl.NumberFormat(i18next.language, {signDisplay: "exceptZero"});
  const timestamp = new Intl.DateTimeFormat(i18next.language, {timeZone: timezone, dateStyle: "short", timeStyle: "short"});
  const days = new Map<number, Entry[]>();
  for (const entry of history?.entries ?? []) {
    const entries = days.get(entry.day) ?? [];
    entries.push(entry);
    days.set(entry.day, entries);
  }

  return <Dialog wide className="score-audit-dialog" title={t("scoreHistory")} close={close}>
    {host && <label className="score-audit-select">{t("scoreAuditPlayer")}
      <select value={player} onChange={e => {
        setPlayer(e.target.value);
        setHistory(undefined);
        setLoading(true);
      }}>
        {members.map(member => <option key={member.id} value={member.id}>{member.nickname}</option>)}
      </select>
    </label>}
    {loading && <LoadingStatus slow={slow} />}
    {error && <p role="alert">{t("unavailable")}</p>}
    {history && <>
      <dl className="my-3">
        <div><dt>{t("scoreEarned")}</dt><dd>{amounts.format(history.earned)}</dd></div>
        <div><dt>{t("scorePenalties")}</dt><dd>{amounts.format(history.penalties)}</dd></div>
        <div><dt>{t("score")}</dt><dd>{history.score}</dd></div>
      </dl>
      {days.size === 0 && <p>{t("scoreNoEvents")}</p>}
      {[...days].map(([day, entries]) => <section className="mb-3" key={day}>
        <h3 className="font-bold">{t("day")} {day}</h3>
        <ul>{entries.map((entry, index) => <li key={index}>
          <span>{entry.action === "day1_game_incident_compensation" && <span aria-hidden="true">🎁 </span>}
            {entry.award ? `🏆 ${t((entry.award === "favorite" || entry.award === "brave" ? "rankedAward_" : "award_") + entry.award)}`
              : t("scoreEvent_" + entry.action)}
            <small><time dateTime={entry.created_at}>{timestamp.format(new Date(entry.created_at))}</time></small>
          </span>
          <strong className="shrink-0">{amounts.format(entry.amount)}</strong>
        </li>)}</ul>
      </section>)}
    </>}
  </Dialog>;
}
