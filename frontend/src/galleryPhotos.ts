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
export function createGalleryCache(fetchPhoto: (id: string, signal: AbortSignal) => Promise<Response>) {
  let allowed = new Set<string>();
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

  function retain(ids: string[]) {
    allowed = new Set(ids);
    for (const id of blobs.keys()) if (!allowed.has(id)) evict(id);
    for (const [id, item] of pending) {
      if (allowed.has(id)) continue;
      pending.delete(id);
      item.controller.abort();
    }
  }

  async function get(id: string): Promise<Blob> {
    if (!allowed.has(id)) throw new Error("not_found");
    const blob = blobs.get(id);
    if (blob) {
      blobs.delete(id);
      blobs.set(id, blob);
      return blob;
    }
    const existing = pending.get(id);
    if (existing) return existing.download;
    const controller = new AbortController();
    const download = loadGalleryPhoto(() => fetchPhoto(id, controller.signal), controller.signal).then(blob => {
      controller.signal.throwIfAborted();
      blobs.set(id, blob);
      cachedBytes += blob.size;
      while (cachedBytes > MAX_CACHE_BYTES || blobs.size > MAX_CACHE_PHOTOS) {
        evict(blobs.keys().next().value!);
      }
      return blob;
    }).finally(() => {
      if (pending.get(id)?.controller === controller) pending.delete(id);
    });
    pending.set(id, {controller, download});
    return download;
  }

  return {get, retain};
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
