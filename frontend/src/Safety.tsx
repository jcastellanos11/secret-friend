import { ConfirmButton, useConfirmation } from "./Confirmation";
import { LoadingButton, LoadingStatus, useSlowRequest } from "./Spinner";
import { Dialog } from "./Dialog";
import { useEffect, useState } from "react";
import i18next from "i18next";
import { apiUrl, restoreSession, type Play } from "./api";
import { photoError } from "./galleryPhotos";

const t = (key: string) => i18next.t(key);
export type Action = (path: string, body?: object, indicator?: string) => void | Promise<void>;

export function Photo({ id, roomId, auto, enlarge, source = "evidence" }: {source?: string; id: string; roomId: string; auto: boolean; enlarge?: boolean}) {
  const [large, setLarge] = useState(false);
  const [show, setShow] = useState(auto);
  const [url, setUrl] = useState("");
  const [failed, setFailed] = useState("");
  const [retry, setRetry] = useState(0);
  const pending = show && !url && !failed;
  const slow = useSlowRequest(pending);
  useEffect(() => {
    if (!show) return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    const fetchPhoto = () => fetch(apiUrl("/api/" + source + "/" + id), {
      headers: {Authorization: "Bearer " + restoreSession(), "X-Room-Id": roomId},
      cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(60_000)]),
    });
    async function load() {
      const response = await fetchPhoto();
      if (!response.ok) throw new Error(photoError(response.status));
      const blob = await response.blob();
      if (!controller.signal.aborted) {
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      }
    }
    load().catch(error => {
      if (!controller.signal.aborted) setFailed(
        ["unauthorized", "forbidden", "not_found", "limited"].includes(error.message) ? error.message : "unavailable");
    });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id, roomId, show, source, retry]);
  if (failed) return <>
    <p role="alert">{t(failed)}</p>
    {(failed === "limited" || failed === "unavailable") &&
      <button type="button" onClick={() => { setFailed(""); setRetry(retry + 1); }}>{t("tryAgain")}</button>}
  </>;
  if (auto && pending) return <LoadingStatus slow={slow} />;
  if (!show || pending) return <>
    <LoadingButton type="button" pending={pending} onClick={() => setShow(true)}>{t("showPhoto")}</LoadingButton>
    {slow && <small role="status">{t("loadingSlow")}</small>}
  </>;
  if (enlarge && url) return <>
    <button className="gallery-thumb" aria-label={t("showPhoto")} aria-haspopup="dialog" onClick={() => setLarge(true)}>
      <img src={url} alt={t("photo")} />
    </button>
    {large && <Dialog wide title={t("photo")} close={() => setLarge(false)}>
      <img className="max-h-[65dvh] mx-auto object-contain" src={url} alt={t("photo")} />
    </Dialog>}
  </>;
  return url && <img className="max-h-96 rounded-xl object-contain" src={url} alt={t("photo")} />;
}

export function Report({kind, target, action}: {
  kind: "note" | "mission" | "photo" | "comment" | "final_note"; target: string; action: Action;
}) {
  const indicator = `reports:${kind}:${target}`;
  const {ask, dialog} = useConfirmation();
  return <details className="text-sm text-orange-900">
    <summary>{t("report")}</summary>
    <form className="panel" onSubmit={e => {
      e.preventDefault();
      const details = e.currentTarget.closest("details");
      const reason = new FormData(e.currentTarget).get("reason");
      ask({
        label: t("sendReport"),
        consequence: t(kind === "mission" ? "confirmMissionReport" :
          kind === "photo" ? "confirmPhotoReport" : kind === "comment" ? "confirmCommentReport" : "confirmNoteReport"),
        execute: async () => {
          await action("reports", {kind, ref: target, reason}, indicator);
          details?.removeAttribute("open");
        },
      });
    }}>
      <small>{t("reportHelp")}</small>
      {kind === "mission" && <small>{t("safeCancel")}</small>}
      <label>{t("reason")}
        <select name="reason">{["otherRisk", "unsafe", "sexual", "abuse", "privacyRisk"].map(key =>
          <option value={key} key={key}>{t(key)}</option>)}</select>
      </label>
      <button aria-haspopup="dialog">{t("sendReport")}</button>
    </form>
    {dialog}
  </details>;
}

export function Safety({play, roomId, action}: {play: Play; roomId: string; action: Action}) {
  return <>
    {play.cases && <details className="panel">
      <summary>{t("review")} · {play.cases.length}</summary>
      {!play.cases.length && <small>{t("noReports")}</small>}
      {play.cases.map(({kind, id, content, reason}) => <article className="panel" key={id}>
        <strong>{t(kind)} · {t(reason)}</strong>
        {kind === "photo" ? <Photo source="reports" id={id} auto={false} roomId={roomId} /> :
          <blockquote>{content.custom ?? content[i18next.language] ?? content.en}</blockquote>}
        <small>{t("reviewHelp")}</small>
        <div className="grid gap-2 sm:grid-cols-2">
          {(["dismiss", "remove", "warn", "expel"] as const).filter(choice => kind !== "comment" || choice === "dismiss" || choice === "remove").map(choice => <ConfirmButton key={choice}
            label={t(choice)} tone={choice === "expel" || choice === "remove" ? "danger" : "warning"}
            consequence={t({
              dismiss: "confirmReportDismiss", remove: kind === "comment" ? "confirmCommentRemove" : "confirmModerationRemove",
              warn: "confirmModerationWarn", expel: "confirmParticipantExpel",
            }[choice])}
            execute={() => action("resolve", {id, action: choice, confirmed: choice === "expel"}, `resolve:${id}:${choice}`)} />)}
        </div>
      </article>)}
    </details>}
  </>;
}
