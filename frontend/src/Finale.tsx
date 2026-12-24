import { LoadingButton } from "./Spinner";
import i18next from "i18next";
import type { Dashboard, Finale } from "./api";
import type { Action } from "./Safety";

const t = (key: string) => i18next.t(key);
export const localTime = (iso: string, timeZone: string) =>
  new Date(iso).toLocaleString(i18next.language, {timeZone, dateStyle: "medium", timeStyle: "short"});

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
