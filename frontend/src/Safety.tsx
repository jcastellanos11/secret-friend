import { LoadingButton, LoadingStatus, PendingAction, useSlowRequest } from "./Spinner";
import { Dialog } from "./Dialog";
import { useContext, useEffect, useState } from "react";
import { localTime } from "./Finale";
import i18next from "i18next";
import { apiUrl, restoreSession, type Play } from "./api";

const t = (key: string) => i18next.t(key);
export type Action = (path: string, body?: object, indicator?: string) => void | Promise<void>;

export function Photo({ id, roomId, auto, enlarge, source = "evidence" }: {source?: string; id: string; roomId: string; auto: boolean; enlarge?: boolean}) {
  const [large, setLarge] = useState(false);
  const [show, setShow] = useState(auto);
  const [url, setUrl] = useState("");
  const [failed, setFailed] = useState(false);
  const pending = show && !url && !failed;
  const slow = useSlowRequest(pending);
  useEffect(() => {
    if (!show) return;
    const controller = new AbortController();
    let objectUrl: string | undefined;
    async function load() {
      const response = await fetch(apiUrl("/api/" + source + "/" + id), {
        headers: {Authorization: "Bearer " + restoreSession(), "X-Room-Id": roomId},
        cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(60_000)]),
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

export function Report({kind, target, action, withinDialog = false}: {
  kind: "note" | "mission" | "photo"; target: string; action: Action; withinDialog?: boolean;
}) {
  const indicator = `reports:${kind}:${target}`;
  const pending = useContext(PendingAction) === indicator;
  const slow = useSlowRequest(withinDialog && pending);
  return <details className="text-sm text-orange-900">
    <summary>{t("report")}</summary>
    <form className="panel" onSubmit={async e => {
      e.preventDefault();
      const details = e.currentTarget.closest("details");
      const reason = new FormData(e.currentTarget).get("reason");
      await action("reports", {kind, ref: target, reason}, indicator);
      details?.removeAttribute("open");
    }}>
      <small>{t("reportHelp")}</small>
      {kind === "mission" && <small>{t("safeCancel")}</small>}
      <label>{t("reason")}
        <select name="reason">{["otherRisk", "unsafe", "sexual", "abuse", "privacyRisk"].map(key =>
          <option value={key} key={key}>{t(key)}</option>)}</select>
      </label>
      <LoadingButton actionKey={indicator}>{t("sendReport")}</LoadingButton>
      {withinDialog && pending && <span role="status" className={slow ? undefined : "sr-only"}>
        {t(slow ? "loadingSlow" : "loading")}
      </span>}
    </form>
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
          {["dismiss", "remove", "warn", "expel"].map(choice => <LoadingButton key={choice} actionKey={`resolve:${id}:${choice}`}
            className={choice === "expel" ? "text-orange-900" : ""}
            onClick={() => {
              if (confirm(choice === "expel" ? t("expelConfirm") : t(choice) + "?")) {
                action("resolve", {id, action: choice, confirmed: choice === "expel"}, `resolve:${id}:${choice}`);
              }
            }}>{t(choice)}</LoadingButton>)}
        </div>
      </article>)}
    </details>}
  </>;
}

export function Gallery({play, roomId, nickname, action, album, timezone}: {
  play: Play; roomId: string; nickname: string; action: Action; album: boolean; timezone: string;
}) {
  const {finale} = play;
  const gallery = album ? play.gallery : play.gallery.filter(photo => photo.day !== null);
  const days = [...new Set(gallery.map(photo => photo.day))];
  const [day, setDay] = useState<number | null>();
  const latest = [...days].reverse().find(d => d !== null);
  const selected = day !== undefined && days.includes(day) ? day : latest ?? days[0];
  return <>
    {finale && !finale.album_open ? <p>{t("albumExpired")}</p> :
      <section className="panel">
        <h2>{t(album ? "album" : "gallery")}</h2>
        {finale && <small>{t("albumUntil")} · {localTime(finale.expires, timezone)} · {timezone}</small>}
        {album && finale?.can_upload && <form onSubmit={e => {
          e.preventDefault();
          const photo = new FormData(e.currentTarget).get("photo");
          if (photo instanceof File) {
            action("meeting", photo);
            setDay(null);
            e.currentTarget.reset();
          }
        }}>
          <label>{t("meeting")}
            <input type="file" name="photo" accept="image/jpeg,image/png,image/webp" required />
          </label>
          <small>{t("meetingHelp")} {t("privacy")}</small>
          <small>{t("until")} · {localTime(finale.upload_until, timezone)} · {timezone}</small>
          <LoadingButton actionKey="meeting" className="primary">{t("addMeeting")}</LoadingButton>
        </form>}
        {!days.length && <small>{t(finale ? "emptyAlbum" : "galleryHelp")}</small>}
        <div className="gallery-days" role="group" aria-label={t("day")}>
          {days.map(d => <button key={d ?? "meeting"} aria-pressed={selected === d} onClick={() => setDay(d)}>
            {d === null ? t("meeting") : t("day") + " " + d}
          </button>)}
        </div>
        <div className="gallery-grid">
        {gallery.filter(p => p.day === selected).map(p => <figure className="panel" key={p.id}>
          <figcaption className="font-semibold">{p.avatar} {p.nickname}</figcaption>
          <Photo source="gallery" id={p.id} roomId={roomId} auto enlarge />
          {p.nickname !== nickname ? <Report kind="photo" target={p.id} action={action} /> :
            p.day === null && <LoadingButton actionKey={"withdraw:" + p.id} onClick={() => {
              if (confirm(t("deleteMeeting"))) action("withdraw", {id: p.id}, "withdraw:" + p.id);
            }}>{t("withdraw")}</LoadingButton>}
        </figure>)}
        </div>
      </section>}
  </>;
}
