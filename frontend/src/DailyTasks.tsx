import i18next from "i18next";
import type { Play } from "./api";
import type { View } from "./Game";

const t = (key: string) => i18next.t(key);

export function DailyTasks({play, hasRecipient, go}: {
  play: Play; hasRecipient: boolean; go: (view: View) => void;
}) {
  if (!play.day) return null;

  const sentToday = play.sent.filter(mission => mission.day === play.day);
  const receivedToday = play.received.filter(mission => mission.day === play.day);
  // Protected cancellations do not satisfy the daily assignment requirement.
  const assigned = sentToday.filter(mission => mission.status !== "protected").length;
  const progress = Math.min(assigned, 3);
  const canAssign = hasRecipient && play.next_attempt !== null;
  const waiting = play.sent.find(mission =>
    mission.status === "offered" || mission.status === "accepted" || mission.status === "submitted");
  const completing = play.received.filter(mission =>
    mission.status === "offered" || mission.status === "accepted").length;
  const evaluating = play.sent.filter(mission =>
    mission.status === "submitted" && !play.hidden_photos.includes(mission.id)).length;
  const completed = receivedToday.some(mission => mission.status === "rated" || mission.status === "auto_rated");
  const rated = sentToday.some(mission => mission.status === "rated");
  const canNote = hasRecipient && !play.sent_note;
  const reviews = play.assigned_reviews?.length ?? 0;
  const compensation = (play.compensation ?? []).filter(m => m.status === "offered").length;
  const compensationReviews = play.compensation_reviews?.length ?? 0;
  const pending = Number(canNote) + Number(canAssign) + completing + evaluating + reviews
    + compensation + compensationReviews;

  const assignStatus = !hasRecipient ? "taskUnavailable"
    : waiting ? waiting.status === "submitted" && play.hidden_photos.includes(waiting.id)
      ? "taskAwaitingReview" : waiting.status
    : !canAssign ? "completeDay"
    : assigned ? "taskOptionalMission" : "taskRequiredMission";

  const tasks = [
    {key: "taskSendNote", view: "sent", state: play.sent_note ? "done" : canNote ? "pending" : "waiting",
      detail: t(play.sent_note ? "taskNoteEarned" : canNote ? "taskNoteOptional" : "taskUnavailable")},
    {key: "taskAssign", view: "assigned", state: canAssign ? "pending" : assigned && !waiting ? "done" : "waiting",
      detail: t(assignStatus)},
    {key: "taskComplete", view: "missions", state: completing ? "pending" : completed ? "done" : "waiting",
      detail: i18next.t("taskCompletionCount", {count: completing})},
    {key: "taskEvaluate", view: "assigned", state: evaluating ? "pending" : rated ? "done" : "waiting",
      detail: i18next.t("taskEvaluationCount", {count: evaluating})},
    ...(compensation + compensationReviews ? [{key: "compensationMissions", view: "compensation", state: "pending",
      detail: i18next.t("compensationTasks", {missions: compensation, reviews: compensationReviews})} as const] : []),
    ...(reviews ? [{key: "secondReviews", view: "secondReviews", state: "pending",
      detail: i18next.t("secondReviewPendingCount", {count: reviews})} as const] : []),
  ] as const;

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
          <progress value={progress} max={3} aria-label={t("taskAssignmentProgress")} />}
      </span>
      {task.key === "taskAssign" && <span className="daily-task-count">{progress}/3</span>}
      <span aria-hidden="true">→</span>
    </button>)}
  </section>;
}
