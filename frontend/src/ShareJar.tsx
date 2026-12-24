import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import i18next from "i18next";
import { Dialog } from "./Dialog";
import { request, restoreSession, type ReceivedGift } from "./api";
import { drawJarShare, jarThemes } from "./drawJarShare";
import { gifts } from "./gifts";
import { jarImage } from "./jarArtwork";

const t = (key: string) => i18next.t(key);

function shareGift(note: ReceivedGift) {
  return {id: note.final_id ? `final:${note.final_id}` : String(note.day), gift: note.sweet ?? ("letter" as const)};
}

function download(file: File) {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = file.name;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function ShareJar({collection, roomId, profile, close}: {
  collection: ReceivedGift[];
  roomId?: string;
  profile: {nickname: string; avatar: string};
  close: () => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [image, setImage] = useState<HTMLImageElement>();
  const [error, setError] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [theme, setTheme] = useState<keyof typeof jarThemes>("cozy");
  const [story, setStory] = useState(false);
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [showName, setShowName] = useState(false);
  const [showAvatar, setShowAvatar] = useState(false);
  const [showCount, setShowCount] = useState(false);
  const [excluded, setExcluded] = useState(() => new Set<string>());
  const [received, setReceived] = useState<ReceivedGift[]>();
  const [loadFailed, setLoadFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const items = useMemo(() => (roomId ? received : collection)?.map(shareGift), [roomId, received, collection]);
  const ready = Boolean(image && items && !error && !loadFailed);
  const defaultTitle = t("jar");
  const count = i18next.t("shareSurprises", {count: items?.length ?? 0});

  useEffect(() => {
    const artwork = new Image();
    artwork.onload = () => setImage(artwork);
    artwork.onerror = () => setError(true);
    artwork.src = jarImage;
    return () => { artwork.onload = null; artwork.onerror = null; };
  }, []);

  useEffect(() => {
    if (!roomId) return;
    const controller = new AbortController();
    request<ReceivedGift[]>("received-notes/gifts", undefined, restoreSession(), roomId, controller.signal)
      .then(notes => { if (!controller.signal.aborted) setReceived(notes.slice().reverse()); },
        () => { if (!controller.signal.aborted) setLoadFailed(true); });
    return () => controller.abort();
  }, [roomId, retry]);

  useLayoutEffect(() => {
    if (!image || !items || !canvas.current) return;
    try {
      drawJarShare(canvas.current, image, {
        theme, story, title: title.trim() || defaultTitle, message,
        name: showName ? profile.nickname : "", avatar: showAvatar ? profile.avatar : "",
        count: showCount ? count : "",
        gifts: items.filter(item => !excluded.has(item.id)).map(item => gifts[item.gift]),
        origin: window.location.origin,
      });
      setError(false);
    } catch { setError(true); }
  }, [image, theme, story, title, defaultTitle, message, showName, showAvatar, showCount, count, profile, items, excluded]);

  async function exportImage(share: boolean) {
    if (!canvas.current || !ready || sharing) return;
    try {
      // Encode synchronously on click so native sharing keeps user activation.
      const png = canvas.current.toDataURL("image/png");
      const bytes = Uint8Array.from(atob(png.slice(png.indexOf(",") + 1)), char => char.charCodeAt(0));
      const file = new File([bytes], "secret-friend-jar.png", {type: "image/png"});
      const payload = {files: [file]};
      if (share && navigator.share && navigator.canShare?.(payload)) {
        setSharing(true);
        try {
          await navigator.share(payload);
          return;
        } catch (err) {
          if (err instanceof DOMException && err.name === "AbortError") return;
        } finally {
          setSharing(false);
        }
      }
      download(file);
    } catch { setError(true); }
  }

  return <Dialog wide className="share-jar" title={t("shareJar")} close={close}>
    <div className="share-jar-layout">
      <div className="share-jar-preview">
        <canvas ref={canvas} role="img" aria-label={t("sharePreview")} hidden={!ready} />
        {!ready && !error && !loadFailed && <p role="status">{t("shareLoading")}</p>}
        {(error || loadFailed) && <p role="alert">{t(loadFailed ? "unavailable" : "shareImageError")}</p>}
        {loadFailed && <button onClick={() => {
          setLoadFailed(false);
          setRetry(value => value + 1);
        }}>{t("tryAgain")}</button>}
      </div>
      <div className="grid min-w-0 gap-2">
        <div className="pair">
          <label>{t("shareTheme")}
            <select value={theme} onChange={e => setTheme(e.target.value as keyof typeof jarThemes)}>
              {Object.keys(jarThemes).map(key => <option value={key} key={key}>{t("shareTheme_" + key)}</option>)}
            </select>
          </label>
          <label>{t("shareFormat")}
            <select value={story ? "story" : "square"} onChange={e => setStory(e.target.value === "story")}>
              <option value="square">{t("shareSquare")}</option>
              <option value="story">{t("shareStory")}</option>
            </select>
          </label>
        </div>
        <label>{t("shareTitle")}<input value={title} placeholder={defaultTitle} maxLength={48}
          onChange={e => setTitle(e.target.value)} /></label>
        <label>{t("shareMessage")}<textarea value={message} maxLength={140} rows={2}
          onChange={e => setMessage(e.target.value)} /></label>
        <label className="share-option"><input type="checkbox" checked={showName}
          onChange={e => setShowName(e.target.checked)} />{t("shareName")}</label>
        <label className="share-option"><input type="checkbox" checked={showAvatar}
          onChange={e => setShowAvatar(e.target.checked)} />{t("shareAvatar")}</label>
        <label className="share-option"><input type="checkbox" checked={showCount}
          onChange={e => setShowCount(e.target.checked)} />{t("shareCount")}</label>
        {items && items.length > 0 && <fieldset>
          <legend>{t("shareIncludedGifts")}</legend>
          <div className="share-gifts">
            {items.map(({id, gift}, index) => <label className="avatar" key={id}>
              <input className="sr-only" type="checkbox" checked={!excluded.has(id)}
                aria-label={`${index + 1}. ${t(gift)}`}
                onChange={e => {
                  const included = e.target.checked;
                  setExcluded(current => {
                    const next = new Set(current);
                    if (included) next.delete(id);
                    else next.add(id);
                    return next;
                  });
                }} />
              <span aria-hidden="true">{gifts[gift]}</span>
            </label>)}
          </div>
        </fieldset>}
      </div>
    </div>
    <div className="mt-4 flex flex-wrap gap-2">
      <button disabled={!ready || sharing} onClick={() => void exportImage(false)}>{t("downloadImage")}</button>
      <button className="primary" disabled={!ready || sharing}
        onClick={() => void exportImage(true)}>{t("shareImage")}</button>
    </div>
  </Dialog>;
}
