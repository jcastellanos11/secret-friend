import { useEffect, useState } from "react";
import i18next from "i18next";
import { restoreSession, type Play } from "./api";

const t = (key: string) => i18next.t(key);
export type Action = (path: string, body?: object) => void;

export function Photo({ id, roomId, auto, source = "evidence" }: {source?: string; id: string; roomId: string; auto: boolean}) {
  const [show, setShow] = useState(auto);
  const [url, setUrl] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!show) return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    async function load() {
      const response = await fetch("/api/" + source + "/" + id, {
        headers: {Authorization: "Bearer " + restoreSession(), "X-Room-Id": roomId},
        cache: "no-store", signal: controller.signal,
      });
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (!controller.signal.aborted) {
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      }
    }
    load().catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id, roomId, show, source]);
  if (failed) return <p role="alert">{t("not_found")}</p>;
  if (!show) return <button onClick={() => setShow(true)}>{t("showPhoto")}</button>;
  return url && <img className="max-h-96 rounded-xl object-contain" src={url} alt={t("photo")} />;
}

export function Report({kind, target, action}: {
  kind: "note" | "mission" | "photo"; target: string; action: Action;
}) {
  return <details className="text-sm text-orange-900">
    <summary>{t("report")}</summary>
    <form className="panel" onSubmit={e => {
      e.preventDefault();
      const reason = new FormData(e.currentTarget).get("reason");
      action("reports", {kind, ref: target, reason});
      e.currentTarget.closest("details")?.removeAttribute("open");
    }}>
      <small>{t("reportHelp")}</small>
      {kind === "mission" && <small>{t("safeCancel")}</small>}
      <label>{t("reason")}
        <select name="reason">{["otherRisk", "unsafe", "sexual", "abuse", "privacyRisk"].map(key =>
          <option value={key} key={key}>{t(key)}</option>)}</select>
      </label>
      <button>{t("sendReport")}</button>
    </form>
  </details>;
}

export function Safety({play, roomId, nickname, action}: {
  play: Play; roomId: string; nickname: string; action: Action;
}) {
  const [day, setDay] = useState<number>();
  const days = [...new Set(play.gallery.map(p => p.day))];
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
          {["dismiss", "remove", "warn", "expel"].map(choice => <button key={choice}
            className={choice === "expel" ? "text-orange-900" : ""}
            onClick={() => {
              if (confirm(choice === "expel" ? t("expelConfirm") : t(choice) + "?")) {
                action("resolve", {id, action: choice, confirmed: choice === "expel"});
              }
            }}>{t(choice)}</button>)}
        </div>
      </article>)}
    </details>}
    <details className="panel" onToggle={e => {if (!e.currentTarget.open) setDay(undefined);}}>
      <summary>{t("gallery")} · {play.gallery.length}</summary>
      {!days.length && <small>{t("galleryHelp")}</small>}
      <div className="flex gap-2 flex-wrap">
        {days.map(d => <button key={d} aria-pressed={day === d} onClick={() => setDay(d)}>
          {t("day")} {d}
        </button>)}
      </div>
      {play.gallery.filter(p => p.day === day).map(p => <figure className="panel" key={p.id}>
        <figcaption className="font-semibold">{p.avatar} {p.nickname}</figcaption>
        <Photo source="gallery" id={p.id} roomId={roomId} auto />
        {p.nickname !== nickname && <Report kind="photo" target={p.id} action={action} />}
      </figure>)}
    </details>
  </>;
}
