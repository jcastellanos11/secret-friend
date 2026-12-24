import {useContext, useEffect, useMemo, useRef, useState} from "react";
import i18next from "i18next";
import type {Dashboard, Standing} from "./api";
import {awards, awardTitleKey} from "./awardPresentation";
import {ceremonyStory, type CeremonyScene} from "./ceremonyStory";
import {Confetti} from "./Confetti";
import {Dialog} from "./Dialog";
import {LoadingButton, PendingAction} from "./Spinner";

const t = (key: string) => i18next.t(key);

export function CeremonySlide({scene, standings, members}: {
  scene: CeremonyScene; standings: Standing[]; members: Dashboard["members"];
}) {
  const person = (player: string) => {
    const member = members.find(entry => entry.id === player);
    return member ? <><span aria-hidden="true">{member.avatar}</span> {member.nickname}</> : t("unavailableMatch");
  };
  const number = new Intl.NumberFormat(i18next.language, {maximumFractionDigits: 2});
  if (scene.kind === "welcome") return <>
    <div className="ceremony-emblem" aria-hidden="true">🏆</div>
    <h1>{t("ceremonyWelcome")}</h1>
  </>;
  if (scene.kind === "jokes") return <>
    <div className="ceremony-emblem" aria-hidden="true">🎭</div>
    <h1>{t("ceremonyJokes")}</h1>
  </>;
  if (scene.kind === "leaderboard") return <>
    <div className="ceremony-emblem" aria-hidden="true">👑</div>
    <h1>{t("ceremonyFinalLeaderboard")}</h1>
    <ol className="ceremony-leaderboard">
      {standings.map(row => <li key={row.player} data-first={row.rank === 1}>
        <strong>#{number.format(row.rank)}</strong>
        <span>{person(row.player)}</span>
        <strong>{number.format(row.score)} {t("points")}</strong>
      </li>)}
    </ol>
  </>;
  const category = scene.category;
  const name = t(awardTitleKey(category, true));
  return <>
    <div className="ceremony-emblem" aria-hidden="true">{awards[category as keyof typeof awards]?.[0] ?? "🏆"}</div>
    {scene.kind !== "intro" && <p className="ceremony-kicker">{t(scene.kind === "nominees" ? "ceremonyNominees" : "ceremonyWinners")}</p>}
    <h1>{name}</h1>
    {scene.kind === "intro" && <p className="ceremony-criterion">{t("rankedCriterion_" + category)}</p>}
    {scene.kind === "nominees" && <ul className="ceremony-people">
      {scene.players.map(player => <li key={player}>{person(player)}</li>)}
    </ul>}
    {scene.kind === "winners" && <>
      <ul className="ceremony-people ceremony-winners">
        {scene.winners.map(({player, metric, points}) => <li key={player}>
          <strong>{person(player)}</strong>
          <span>{number.format(metric)} · {t("ceremonyMetric_" + category)}</span>
          <strong>{points > 0 ? "+" : ""}{number.format(points)} {t("points")}</strong>
        </li>)}
      </ul>
    </>}
  </>;
}

export function Ceremony({standings, members, finish, publish, publishError}: {
  standings: Standing[]; members: Dashboard["members"]; finish: () => void;
  publish?: () => void | Promise<void>; publishError?: string;
}) {
  const publishing = useContext(PendingAction) === "finale-publish";
  const story = useMemo(() => ceremonyStory(standings), [standings]);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [replay, setReplay] = useState(0);
  const last = story.length - 1;
  const step = Math.min(index, last);
  const scene = story[step];
  const sceneKey = replay + ":" + step + ":" + scene.kind + ":" + ("category" in scene ? scene.category : "");
  const playback = useRef({scene: "", remaining: 0});
  const nextButton = useRef<HTMLButtonElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const duration = scene.kind === "nominees" ? Math.max(6500, scene.players.length * 1200)
    : scene.kind === "winners" ? Math.max(6500, scene.winners.length * 1600) : 5000;

  useEffect(() => {
    scroller.current?.scrollTo(0, 0);
  }, [sceneKey]);

  useEffect(() => {
    if (!playing || step >= last) return;
    if (playback.current.scene !== sceneKey) playback.current = {scene: sceneKey, remaining: duration};
    const clock = playback.current;
    const start = performance.now();
    const timer = window.setTimeout(() => setIndex(step + 1), clock.remaining);
    return () => {
      window.clearTimeout(timer);
      clock.remaining = Math.max(0, clock.remaining - (performance.now() - start));
    };
  }, [playing, sceneKey, duration, step, last]);

  useEffect(() => {
    function pauseWhenHidden() {
      if (document.hidden) setPlaying(false);
    }
    document.addEventListener("visibilitychange", pauseWhenHidden);
    return () => document.removeEventListener("visibilitychange", pauseWhenHidden);
  }, []);

  function next() {
    if (publishing) return;
    if (step === last) {
      if (publish) void publish();
      else finish();
    }
    else setIndex(step + 1);
  }
  function previous() {
    if (!publishing && step > 0) setIndex(step - 1);
  }

  return <Dialog title={t("ceremonyTitle")} close={finish} className="ceremony" focusOnOpen={nextButton} busy={publishing}>
    <section className="ceremony-frame" data-award={"category" in scene ? scene.category : undefined}
      data-chapter={"chapter" in scene ? scene.chapter : scene.kind}
      onKeyDown={event => {
        if (publishing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        if (event.key === "ArrowLeft") {
          event.preventDefault();
          previous();
        } else if (event.key === "ArrowRight" && step < last) {
          event.preventDefault();
          next();
        }
      }}>
      <div className="ceremony-progress" role="progressbar" aria-label={t("ceremonyProgress")}
        aria-valuenow={step + 1} aria-valuemin={1} aria-valuemax={story.length}
        aria-valuetext={i18next.t("ceremonyStep", {step: step + 1, total: story.length})}>
        {story.map((_, position) => <span key={position} data-state={position === step ? "current"
          : position < step ? "past" : "future"} />)}
      </div>
      <small className="ceremony-step" aria-live="polite">
        {i18next.t("ceremonyStep", {step: step + 1, total: story.length})}
        {"category" in scene && " · " + t(awardTitleKey(scene.category, true))}
        {scene.kind === "nominees" && " · " + t("ceremonyNominees")}
        {scene.kind === "winners" && " · " + t("ceremonyWinners")}
        {scene.kind === "leaderboard" && " · " + t("ceremonyFinalLeaderboard")}
      </small>
      <div ref={scroller} className="ceremony-stage">
        <div key={sceneKey} className="ceremony-scene" data-scene={scene.kind}>
          <CeremonySlide scene={scene} standings={standings} members={members} />
        </div>
      </div>
      {(scene.kind === "winners" || scene.kind === "leaderboard") && <Confetti key={sceneKey} />}
      <div className="ceremony-controls">
        {publish && publishError && <p className="ceremony-publish-error" role="alert">{t(publishError)}</p>}
        <div className="ceremony-playback">
          <button type="button" className="ceremony-button" disabled={publishing || step === last}
            onClick={() => setPlaying(value => !value)}>{t(playing && step < last ? "ceremonyPause" : "ceremonyAuto")}</button>
          <button type="button" className="ceremony-button" disabled={publishing} onClick={() => {
            setIndex(0);
            setPlaying(false);
            setReplay(value => value + 1);
          }}>{t("ceremonyReplay")}</button>
          {step < last && <button type="button" className="ceremony-button" disabled={publishing} onClick={() => {
            if (publish) {
              setPlaying(false);
              setIndex(last);
            } else finish();
          }}>{t("ceremonySkip")}</button>}
        </div>
        <div className="ceremony-navigation">
          <button type="button" className="ceremony-button" disabled={publishing || step === 0} onClick={previous}>← {t("ceremonyPrevious")}</button>
          <LoadingButton type="button" ref={nextButton} actionKey="finale-publish"
            className="ceremony-button ceremony-next" onClick={next}>
            {t(step === last ? publish ? "ceremonyPublish" : "trophyRoom" : "ceremonyNext")} →
          </LoadingButton>
        </div>
      </div>
    </section>
  </Dialog>;
}
