import i18next from "i18next";
import type { Play } from "./api";
import type { View } from "./Game";

const t = (key: string) => i18next.t(key);

export function DailyTasks({play, hasRecipient, go}: {
  play: Play; hasRecipient: boolean; go: (view: View) => void;
}) {
  const finale = play.finale;
  const showVote = Boolean(finale && !finale.standings);
  const voting = Boolean(finale?.voting);
  const saved = Boolean(finale?.ballot);
  if (!play.day && !showVote) return null;

  const sentToday = play.sent.filter(mission => mission.day === play.day);
  const receivedToday = play.received.filter(mission => mission.day === play.day);
  const {assigned, assignments, assignment_block, completions_left} = play.mission_limits;
  const minimumMet = sentToday.some(mission => mission.status !== "protected");
  const canAssign = play.next_attempt !== null;
  const completing = play.received.filter(mission =>
    mission.status === "offered" || (mission.status === "accepted" && completions_left > 0)).length;
  const evaluating = play.sent.filter(mission =>
    mission.status === "submitted" && !play.hidden_photos.includes(mission.id)).length;
  const completed = receivedToday.some(mission => mission.status === "rated" || mission.status === "auto_rated");
  const rated = sentToday.some(mission => mission.status === "rated");
  const canNote = hasRecipient && !play.sent_note;
  const reviews = play.assigned_reviews?.length ?? 0;
  const compensation = (play.compensation ?? []).filter(m => m.status === "offered").length;
  const bonus = (play.bonus ?? []).filter(m => m.status === "offered").length;
  const bonusReviews = play.bonus_reviews?.length ?? 0;
  const compensationReviews = play.compensation_reviews?.length ?? 0;
  const pending = (play.day ? Number(canNote) + Number(canAssign) + completing + evaluating + reviews
    + compensation + compensationReviews + bonus + bonusReviews : 0) + Number(voting && !saved);

  const assignStatus = !canAssign ? assignment_block ?? "mission_blocked"
    : minimumMet ? "taskOptionalMission" : "taskRequiredMission";

  const ordinaryTasks = [
    {key: "taskSendNote", view: "sent", state: play.sent_note ? "done" : canNote ? "pending" : "waiting",
      detail: t(play.sent_note ? "taskNoteEarned" : canNote ? "taskNoteOptional" : "taskUnavailable")},
    {key: "taskAssign", view: "assigned", state: assigned === assignments ? "done" : canAssign ? "pending" : "waiting",
      detail: t(assignStatus)},
    {key: "taskComplete", view: "missions", state: completing ? "pending" : completed ? "done" : "waiting",
      detail: i18next.t("taskCompletionCount", {count: completing})},
    {key: "taskEvaluate", view: "assigned", state: evaluating ? "pending" : rated ? "done" : "waiting",
      detail: i18next.t("taskEvaluationCount", {count: evaluating})},
    ...(compensation + compensationReviews ? [{key: "compensationMissions", view: "compensation", state: "pending",
      detail: i18next.t("compensationTasks", {missions: compensation, reviews: compensationReviews})} as const] : []),
    ...(bonus + bonusReviews ? [{key: "bonusMission", view: "bonus", state: "pending",
      detail: i18next.t("compensationTasks", {missions: bonus, reviews: bonusReviews})} as const] : []),
    ...(reviews ? [{key: "secondReviews", view: "secondReviews", state: "pending",
      detail: i18next.t("secondReviewPendingCount", {count: reviews})} as const] : []),
  ] as const;

  const tasks = [
    ...(play.day ? ordinaryTasks : []),
    ...(showVote ? [{key: "voting", view: "voting", state: saved ? "done" : voting ? "pending" : "waiting",
      detail: t(saved ? (voting ? "voteSavedEditable" : "voteSaved") : voting ? "voteTask" : "votingEnded")} as const] : []),
  ];
  return <section className="daily-tasks">
    <div className="daily-tasks-heading">
      <h2>{t("todayTasks")}</h2>
      <small>{i18next.t("taskPendingCount", {count: pending})}</small>
    </div>
    {tasks.map(task => <button key={task.key} type="button" className="daily-task"
      data-state={task.state} onClick={() => go(task.view)}>
      <span className="daily-task-icon" aria-hidden="true">{task.state === "done" ? "✓" : task.state === "pending" ? "○" : "–"}</span>
      <span className="daily-task-copy">
        <strong>{t(task.key)}</strong>
        <span className="sr-only"> · {t("taskState_" + task.state)}</span>
        <small>{task.detail}</small>
        {task.key === "taskAssign" &&
          <progress value={assigned} max={assignments} aria-label={t("taskAssignmentProgress")} />}
      </span>
      {task.key === "taskAssign" && <span className="daily-task-count">{assigned}/{assignments}</span>}
      <span aria-hidden="true">→</span>
    </button>)}
  </section>;
}
