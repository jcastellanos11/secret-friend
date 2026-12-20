const MAX_CONCURRENT = 3;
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
