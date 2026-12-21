import { useEffect, useRef, useState, type KeyboardEvent, type RefObject, type TouchEvent } from "react";
import i18next from "i18next";
import { request, restoreSession, type GalleryEntry, type GalleryInteractions, type GalleryReaction, type Play } from "./api";
import { ConfirmButton } from "./Confirmation";
import { Dialog } from "./Dialog";
import { localTime } from "./Finale";
import { galleryIndex, gallerySwipe, type GalleryCache } from "./galleryPhotos";
import { Report, type Action } from "./Safety";
import { LoadingButton, LoadingStatus, useSlowRequest } from "./Spinner";

const t = (key: string) => i18next.t(key);
const reactions = {angry: "😡", sick: "🤮", heart: "❤️", laugh: "😂", confused: "😕"} as const;

function photoMessage(error: unknown) {
  const key = error instanceof Error ? error.message : "";
  return ["unauthorized", "forbidden", "not_found", "limited", "invalid"].includes(key) ? key : "unavailable";
}

function useGalleryImage(cache: GalleryCache, id?: string) {
  const [image, setImage] = useState<{cache: GalleryCache; id: string; url?: string; error?: string}>();
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!id) return;
    let disposed = false;
    let objectUrl: string | undefined;
    setImage(undefined);
    cache.get(id).then(blob => {
      if (disposed) return;
      objectUrl = URL.createObjectURL(blob);
      setImage({cache, id, url: objectUrl});
    }).catch(error => {
      if (!disposed) setImage({cache, id, error: photoMessage(error)});
    });
    return () => {
      disposed = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [cache, id, retry]);

  const current = image?.id === id && image?.cache === cache ? image : undefined;
  return {url: current?.url, error: current?.error, reload: () => {
    setImage(undefined);
    setRetry(value => value + 1);
  }};
}

function GalleryTile({photo, cache, open}: {photo: GalleryEntry; cache: GalleryCache; open: () => void}) {
  const tile = useRef<HTMLButtonElement>(null);
  const [near, setNear] = useState(false);
  const {url, error} = useGalleryImage(cache, near ? photo.id : undefined);
  useEffect(() => {
    if (!tile.current) return;
    if (typeof IntersectionObserver === "undefined") {
      setNear(true);
      return;
    }
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setNear(true);
        observer.disconnect();
      }
    }, {rootMargin: "120px 0px"});
    observer.observe(tile.current);
    return () => observer.disconnect();
  }, []);

  const counts = (Object.keys(reactions) as GalleryReaction[]).filter(reaction => (photo.counts[reaction] ?? 0) > 0);
  const comments = photo.comments.length;
  return <article className="gallery-tile">
    <button ref={tile} type="button" aria-haspopup="dialog"
      aria-label={i18next.t("openGalleryPhoto", {name: photo.nickname})} onClick={open}>
      <span className={"gallery-preview" + (!url && !error ? " gallery-skeleton" : "")}>
        {url ? <img src={url} alt="" decoding="async" /> : error && <span>{t("galleryPreviewUnavailable")}</span>}
      </span>
      <span className="gallery-uploader"><span aria-hidden="true">{photo.avatar}</span> {photo.nickname}</span>
    </button>
    {(counts.length > 0 || comments > 0) && <div className="gallery-counts">
      {counts.map(reaction => <span key={reaction}>
        <span aria-hidden="true">{reactions[reaction]} {photo.counts[reaction]}</span>
        <span className="sr-only">{i18next.t(`galleryReaction_${reaction}`, {count: photo.counts[reaction]})}</span>
      </span>)}
      {comments > 0 && <span>
        <span aria-hidden="true">💬 {comments}</span>
        <span className="sr-only">{t("galleryComments")} · {comments}</span>
      </span>}
    </div>}
  </article>;
}

function Carousel({photos, startId, focus, cache, action, nickname, write}: {
  photos: GalleryEntry[]; cache: GalleryCache; action: Action; nickname: string;
  startId: string; focus: RefObject<HTMLElement | null>;
  write: (path: string, body: object, photoId: string) => Promise<void>;
}) {
  const [selected, setSelected] = useState(startId);
  const [full, setFull] = useState(false);
  const touch = useRef<{x: number; y: number} | null>(null);
  const fullCarousel = useRef<HTMLDivElement>(null);
  const lastSwipe = useRef(0);
  const index = Math.max(0, photos.findIndex(photo => photo.id === selected));
  const photo = photos[index];
  const id = photo.id;
  const {url, error, reload} = useGalleryImage(cache, id);
  const slow = useSlowRequest(!url && !error);
  const previous = photos[index - 1]?.id;
  const next = photos[index + 1]?.id;

  useEffect(() => {
    if (url) for (const neighbor of [previous, next]) {
      if (neighbor) void cache.get(neighbor).catch(() => {});
    }
  }, [cache, url, previous, next]);

  const move = (command: string) => setSelected(photos[galleryIndex(index, photos.length, command)].id);
  const keyboard = (event: KeyboardEvent) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      move(event.key);
    }
  };
  const touchStart = (event: TouchEvent) => {
    const finger = event.touches[0];
    touch.current = event.touches.length === 1 ? {x: finger.clientX, y: finger.clientY} : null;
  };
  const touchEnd = (event: TouchEvent) => {
    const start = touch.current;
    touch.current = null;
    if (!start) return;
    const finger = event.changedTouches[0];
    const step = gallerySwipe(finger.clientX - start.x, finger.clientY - start.y);
    if (step) {
      lastSwipe.current = Date.now();
      move(step);
    }
  };
  const caption = <span>{photo.avatar} {photo.nickname}</span>;
  const controls = <div className="gallery-controls">
    <button type="button" aria-label={t("previousPhoto")} disabled={!previous} onClick={() => move("ArrowLeft")}>‹</button>
    <span aria-live="polite">{i18next.t("photoCounter", {current: index + 1, total: photos.length})}</span>
    <button type="button" aria-label={t("nextPhoto")} disabled={!next} onClick={() => move("ArrowRight")}>›</button>
  </div>;
  const content = error ? <div>
    <p role="alert">{t(error)}</p>
    {(error === "limited" || error === "unavailable") && <button type="button" onClick={reload}>{t("tryAgain")}</button>}
  </div> : <LoadingStatus slow={slow} />;

  return <>
    <section ref={focus} className="gallery-carousel" tabIndex={0} aria-label={t("photoCarousel")} onKeyDown={keyboard}>
      <div className="gallery-frame" onTouchStart={touchStart} onTouchEnd={touchEnd}
        onTouchCancel={() => { touch.current = null; }}>
        {url ? <button type="button" aria-label={t("fullscreenPhoto")} aria-haspopup="dialog"
          onClick={() => { if (Date.now() - lastSwipe.current > 400) setFull(true); }}>
          <img src={url} alt={t("photo")} decoding="async" />
        </button> : content}
      </div>
      <div className="gallery-caption">{caption}{controls}</div>
    </section>
    {full && <Dialog wide className="gallery-fullscreen" title={t("photo")} focusOnOpen={fullCarousel} close={() => setFull(false)}>
      <div ref={fullCarousel} tabIndex={0} aria-label={t("photoCarousel")} onKeyDown={keyboard}>
        <div className="gallery-frame" onTouchStart={touchStart} onTouchEnd={touchEnd}
          onTouchCancel={() => { touch.current = null; }}>
          {url ? <img src={url} alt={t("photo")} /> : content}
        </div>
        <div className="gallery-caption">{caption}{controls}</div>
      </div>
    </Dialog>}
    {photo.nickname !== nickname ? <Report kind="photo" target={id} action={action} key={`photo-report:${id}`} /> :
      photo.day === null && <ConfirmButton label={t("withdraw")} consequence={t("confirmMeetingDelete")} tone="danger"
        execute={() => action("withdraw", {id}, "withdraw:" + id)} />}
    <PhotoSocial key={id} photo={photo} write={write} action={action} />
  </>;
}

function PhotoSocial({photo, write, action}: {
  photo: GalleryEntry; action: Action;
  write: (path: string, body: object, photoId: string) => Promise<void>;
}) {
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [draft, setDraft] = useState("");
  const inFlight = useRef(false);
  const slow = useSlowRequest(Boolean(pending));
  async function save(path: string, body: object, key: string) {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(key);
    setError("");
    try {
      await write(path, body, photo.id);
      if (key === "comment") setDraft("");
    } catch (error) {
      setError(photoMessage(error));
    } finally {
      inFlight.current = false;
      setPending("");
    }
  }
  return <div className="gallery-social">
    <div className="gallery-reactions" role="group" aria-label={t("galleryReactions")}>
      {(Object.keys(reactions) as GalleryReaction[]).map(reaction =>
        <LoadingButton key={reaction} type="button" pending={pending === reaction} disabled={Boolean(pending)}
          aria-label={i18next.t(`galleryReaction_${reaction}`, {count: photo.counts[reaction] ?? 0})}
          aria-pressed={photo.reaction === reaction}
          onClick={() => void save("react", {id: photo.id, reaction: photo.reaction === reaction ? null : reaction}, reaction)}>
          <span aria-hidden="true">{reactions[reaction]} {photo.counts[reaction] ?? 0}</span>
        </LoadingButton>
      )}
    </div>
    <details>
      <summary>{t("galleryComments")} · {photo.comments.length}</summary>
      <ul className="gallery-comments">
        {photo.comments.map(comment => <li key={comment.id}>
          <strong>{t("anonymousCommenter")}</strong>
          <p>{comment.body}</p>
          {comment.own ? <LoadingButton type="button" pending={pending === comment.id} disabled={Boolean(pending)}
            onClick={() => void save("delete-comment", {id: comment.id}, comment.id)}>{t("deleteComment")}</LoadingButton> :
            <Report kind="comment" target={comment.id} action={action} />}
        </li>)}
      </ul>
      <form onSubmit={event => {
        event.preventDefault();
        if (draft.trim()) void save("comment", {id: photo.id, body: draft}, "comment");
      }}>
        <label>{t("galleryWriteComment")}
          <textarea required maxLength={600} rows={2} value={draft}
            onChange={event => setDraft(Array.from(event.target.value).slice(0, 300).join(""))} />
        </label>
        <LoadingButton pending={pending === "comment"} disabled={Boolean(pending) || !draft.trim()}>{t("postComment")}</LoadingButton>
      </form>
    </details>
    {error && <p role="alert">{t(error)}</p>}
    {slow && <small role="status">{t("loadingSlow")}</small>}
  </div>;
}

export function Gallery({play, roomId, nickname, action, album, timezone, cache}: {
  play: Play; roomId: string; nickname: string; action: Action; album: boolean; timezone: string; cache: GalleryCache;
}) {
  const {finale} = play;
  const base = play.gallery;
  const expired = finale?.album_open === false;
  const section = useRef<HTMLElement>(null);
  const [near, setNear] = useState(false);
  const [snapshot, setSnapshot] = useState<{base: Play["gallery"]; cache: GalleryCache; photos: GalleryEntry[]}>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [day, setDay] = useState<number | null>();
  const [detail, setDetail] = useState<{id: string; scrollTop: number}>();
  const detailFocus = useRef<HTMLElement>(null);
  const revision = useRef(0);
  useEffect(() => {
    if (!section.current || expired) return;
    if (typeof IntersectionObserver === "undefined") {
      setNear(true);
      return;
    }
    const observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) {
        setNear(true);
        observer.disconnect();
      }
    }, {rootMargin: "250px"});
    observer.observe(section.current);
    return () => observer.disconnect();
  }, [expired]);

  useEffect(() => {
    if (!near || expired) return;
    let disposed = false;
    let pending = false;
    async function refresh() {
      if (document.hidden || pending) return;
      pending = true;
      const version = revision.current;
      try {
        const photos = await request<GalleryEntry[]>("gallery/feed", undefined, restoreSession(), roomId);
        if (disposed || version !== revision.current) return;
        cache.retain(photos.map(photo => photo.id));
        setSnapshot({base, cache, photos});
        setError("");
      } catch (error) {
        if (disposed) return;
        const key = photoMessage(error);
        if (key === "unauthorized" || key === "forbidden") {
          cache.retain([]);
          setSnapshot({base, cache, photos: []});
        }
        setError(key);
      } finally {
        pending = false;
      }
    }
    void refresh();
    const timer = window.setInterval(() => void refresh(), 30_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      disposed = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [near, roomId, base, expired, cache, retry]);

  async function write(path: string, body: object, photoId: string) {
    const result = await request<GalleryInteractions>("gallery/" + path, body, restoreSession(), roomId);
    revision.current++;
    setSnapshot(current => current?.cache === cache ? {
      ...current, photos: current.photos.map(photo => photo.id === photoId ? {...photo, ...result} : photo),
    } : current);
  }

  const authorized = snapshot?.cache === cache ? snapshot : undefined;
  const photos = authorized?.base === base ? authorized.photos : authorized?.photos.filter(
    photo => base.some(entry => entry.id === photo.id)) ?? [];
  const gallery = album ? photos : photos.filter(photo => photo.day !== null);
  const days = [...new Set(gallery.map(photo => photo.day))];
  const latest = [...days].reverse().find(day => day !== null);
  const selected = day !== undefined && days.includes(day) ? day : latest ?? days[0];
  const slides = gallery.filter(photo => photo.day === selected);
  const detailOpen = Boolean(detail && day === selected && slides.length);
  useEffect(() => {
    if (detail && (!detailOpen || expired)) setDetail(undefined);
  }, [detail, detailOpen, expired]);

  function closeDetail() {
    if (!detail) return;
    setDetail(undefined);
    window.requestAnimationFrame(() => window.scrollTo({top: detail.scrollTop, behavior: "instant"}));
  }

  if (expired) return <p>{t("albumExpired")}</p>;
  return <section className="panel" ref={section}>
    <h2>{t(album ? "album" : "gallery")}</h2>
    {finale && <small>{t("albumUntil")} · {localTime(finale.expires, timezone)} · {timezone}</small>}
    {album && finale?.can_upload && <form onSubmit={event => {
      event.preventDefault();
      const photo = new FormData(event.currentTarget).get("photo");
      if (photo instanceof File) {
        action("meeting", photo);
        setDay(null);
        event.currentTarget.reset();
      }
    }}>
      <label>{t("meeting")}<input type="file" name="photo" accept="image/jpeg,image/png,image/webp" required /></label>
      <small>{t("meetingHelp")} {t("privacy")}</small>
      <small>{t("until")} · {localTime(finale.upload_until, timezone)} · {timezone}</small>
      <LoadingButton actionKey="meeting" className="primary">{t("addMeeting")}</LoadingButton>
    </form>}
    {error && <p role="status">{t(error)}{" "}<button type="button" onClick={() => setRetry(value => value + 1)}>{t("tryAgain")}</button></p>}
    {!authorized && !error && near && <LoadingStatus />}
    {authorized && !days.length && !error && <small>{t(finale ? "emptyAlbum" : "galleryHelp")}</small>}
    <div className="gallery-days" role="group" aria-label={t("day")}>
      {days.map(day => <button type="button" key={day ?? "meeting"} aria-pressed={selected === day} onClick={() => setDay(day)}>
        {day === null ? t("meeting") : t("day") + " " + day}
      </button>)}
    </div>
    <div className="gallery-grid">
      {slides.map(photo => <GalleryTile key={photo.id} photo={photo} cache={cache} open={() => {
        setDay(photo.day);
        setDetail({id: photo.id, scrollTop: window.scrollY});
      }} />)}
    </div>
    {detail && detailOpen && <Dialog wide title={t("galleryPhotoDetails")} className="gallery-detail"
      focusOnOpen={detailFocus} close={closeDetail}>
      <Carousel startId={detail.id} focus={detailFocus} photos={slides} cache={cache} action={action}
        nickname={nickname} write={write} />
    </Dialog>}
  </section>;
}
