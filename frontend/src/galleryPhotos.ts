const MAX_CONCURRENT = 3;
const MAX_CACHE_BYTES = 48 * 1024 * 1024;
const MAX_CACHE_PHOTOS = 192;
let active = 0;
const waiting: (() => void)[] = [];

async function withGallerySlot<T>(load: () => Promise<T>, signal: AbortSignal): Promise<T> {
  if (active < MAX_CONCURRENT) active++;
  else await new Promise<void>(resolve => waiting.push(resolve));
  try {
    signal.throwIfAborted();
    return await load();
  } finally {
    const next = waiting.shift();
    if (next) next();
    else active--;
  }
}

export function photoError(status: number) {
  switch (status) {
    case 401: return "unauthorized";
    case 403: return "forbidden";
    case 404: return "not_found";
    case 429: return "limited";
    default: return "unavailable";
  }
}

export async function loadGalleryPhoto(load: () => Promise<Response>, signal: AbortSignal): Promise<Blob> {
  for (let attempt = 0; ; attempt++) {
    const result = await withGallerySlot(async () => {
      const response = await load();
      if (response.ok) return await response.blob();
      if (response.status !== 429 || attempt >= 2) throw new Error(photoError(response.status));
      const retryAfter = response.headers.get("Retry-After");
      const delay = retryAfter ? (Number.isFinite(Number(retryAfter)) ? Number(retryAfter) * 1000 :
        Date.parse(retryAfter) - Date.now()) : NaN;
      return Number.isFinite(delay) ? Math.max(0, delay) : (attempt + 1) * 1000;
    }, signal);
    if (result instanceof Blob) return result;
    if (result > 30_000) throw new Error("limited");
    await new Promise<void>(resolve => setTimeout(resolve, result));
  }
}

// One in-memory cache per authenticated Room. Every response remains private and no-store.
export type GalleryVariant = "full" | "thumbnail";
type GalleryPhotoVersion = {id: string; image_version?: string | null};

export function createGalleryCache(fetchPhoto: (id: string, signal: AbortSignal, variant: GalleryVariant) => Promise<Response>) {
  let allowed = new Map<string, string>();
  let cachedBytes = 0;
  const blobs = new Map<string, Blob>();
  const pending = new Map<string, {controller: AbortController; download: Promise<Blob>}>();

  function evict(id: string) {
    const blob = blobs.get(id);
    if (blob) {
      cachedBytes -= blob.size;
      blobs.delete(id);
    }
  }

  function retain(photos: (string | GalleryPhotoVersion)[]) {
    allowed = new Map(photos.map(photo => typeof photo === "string" ? [photo, ""] : [photo.id, photo.image_version ?? ""]));
    const keys = new Set<string>();
    for (const [id, version] of allowed) {
      keys.add(`${id}:${version}:full`);
      keys.add(`${id}:${version}:thumbnail`);
    }
    for (const key of blobs.keys()) if (!keys.has(key)) evict(key);
    for (const [key, item] of pending) {
      if (keys.has(key)) continue;
      pending.delete(key);
      item.controller.abort();
    }
  }

  function cancelPending() {
    for (const item of pending.values()) item.controller.abort();
    pending.clear();
  }

  async function get(id: string, variant: GalleryVariant = "full"): Promise<Blob> {
    const version = allowed.get(id);
    if (version === undefined) throw new Error("not_found");
    const key = `${id}:${version}:${variant}`;
    const blob = blobs.get(key);
    if (blob) {
      blobs.delete(key);
      blobs.set(key, blob);
      return blob;
    }
    const existing = pending.get(key);
    if (existing) return existing.download;
    const controller = new AbortController();
    const download = loadGalleryPhoto(() => fetchPhoto(id, controller.signal, variant), controller.signal).then(blob => {
      controller.signal.throwIfAborted();
      blobs.set(key, blob);
      cachedBytes += blob.size;
      while (cachedBytes > MAX_CACHE_BYTES || blobs.size > MAX_CACHE_PHOTOS) {
        evict(blobs.keys().next().value!);
      }
      return blob;
    }).finally(() => {
      if (pending.get(key)?.controller === controller) pending.delete(key);
    });
    pending.set(key, {controller, download});
    return download;
  }

  return {get, retain, cancelPending};
}

export type GalleryCache = ReturnType<typeof createGalleryCache>;

export function galleryIndex(index: number, size: number, command: string) {
  if (size < 1 || command === "Home") return 0;
  if (command === "End") return size - 1;
  if (command === "ArrowLeft") return Math.max(0, index - 1);
  if (command === "ArrowRight") return Math.min(size - 1, index + 1);
  return index;
}

export function gallerySwipe(x: number, y: number) {
  return Math.abs(x) >= 45 && Math.abs(x) > Math.abs(y) * 1.3 ?
    (x < 0 ? "ArrowRight" : "ArrowLeft") : null;
}
