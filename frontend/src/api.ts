const apiOrigin = (import.meta.env?.VITE_API_ORIGIN ?? "").trim().replace(/\/+$/, "");

export function apiUrl(path: string) {
  return apiOrigin + path;
}

export type Health = { status: "ok"; timestamp: string };

export async function getHealth(): Promise<Health> {
  const response = await fetch(apiUrl("/health"), {
    cache: "no-store",
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error("health_unavailable");
  const data: unknown = await response.json();
  if (
    !data || typeof data !== "object" ||
    !("status" in data) || data.status !== "ok" ||
    !("timestamp" in data) || typeof data.timestamp !== "string" ||
    !Number.isFinite(Date.parse(data.timestamp))
  ) throw new Error("invalid_health");
  return { status: data.status, timestamp: data.timestamp };
}

export type Settings = {
  days: number; capacity: number; timezone: string; start_date: string;
  teasing: boolean; vote_time: string; vote_close_time: string | null; reveal_time: string;
  minimum: string | null; maximum: string | null; currency: string | null;
};
type Player = { nickname: string; avatar: string };
export type DailyNote = {day: number; body: string; sweet: import("./gifts").Sweet | null};
export type FinalNote = Pick<DailyNote, "body" | "sweet"> & {id: string};
export type ReceivedNote = DailyNote & {final_id: string | null};
export type ReceivedGift = Omit<ReceivedNote, "body">;
export type ReceivedNotePage = {notes: ReceivedNote[]; count: number; page: number; pages: number};
type Prompt = Record<string, string>;
export type Mission = {
  id: string; day: number; prompt: Prompt; rating: number | null; deadline: string | null;
  replace_until?: string | null; photo_revision?: string | null;
  status: "offered" | "accepted" | "submitted" | "rated" | "auto_rated" | "rejected" | "protected" | "expired";
};
export type AwardNomination = {
  category: string; kind: "positive" | "joke"; rank: number; metric: number; winner: boolean; points: number;
};
export type Standing = {
  player: string; recipient: string | null; score: number; rank: number; awards: string[]; award_results?: AwardNomination[];
  notes: number; assigned: number; completed: number; declined: number; rejected_by_friend: number;
  committed_days: number; unfinished: number; missed: number; mean_rating: number | null; favorites: number;
};
export type Finale = {
  reveal: string; voting_closes: string; upload_until: string; expires: string; voting: boolean;
  can_send_notes: boolean; notes_sent: number; note_limit: number;
  can_guess: boolean; can_upload: boolean; album_open: boolean;
  ballot: {guess: string | null; favorite: string | null} | null;
  standings: Standing[] | null;
  published: boolean;
};
export function awaitingPublication(finale?: Finale | null) {
  return finale?.standings != null && finale.published !== true;
}
export type SecondReviewResult = {status: "pending" | "completed" | "expired"; rating: number | null; definitive: number; deadline: string | null};
export type CompensationMission = {
  id: string; day: number; prompt: Prompt; status: "offered" | "submitted" | "rated" | "auto_rated" | "expired";
  deadline: string | null; rating: number | null; has_photo: boolean;
  replace_until?: string | null; photo_revision?: string | null;
};
export type GalleryReaction = "angry" | "sick" | "heart" | "laugh" | "confused";
export type GalleryInteractions = {
  counts: Partial<Record<GalleryReaction, number>>;
  reaction: GalleryReaction | null;
  comments: {id: string; body: string; own: boolean}[];
};
export type GalleryEntry = Player & {id: string; day: number | null; image_version?: string | null} & GalleryInteractions;
type AssignmentBlock = "day_closed" | "taskUnavailable" | "missionRecipientRejectionLimit"
  | "missionAssignmentLimit" | "missionAttemptLimit";
export type Play = {
  mission_limits: {
    assigned: number; assignments: number; assignment_block: AssignmentBlock | null;
    completions_left: number; rejections_left: number;
  };
  bonus: CompensationMission[];
  bonus_reviews: {id: string; prompt: Prompt; deadline: string}[];
  bonus_choices: Record<string, Prompt>;
  compensation: CompensationMission[];
  compensation_reviews: {id: string; prompt: Prompt; deadline: string}[];
  compensation_checkpoint: string | null;
  review_requests: Record<string, string>;
  review_results: Record<string, SecondReviewResult>;
  assigned_reviews: {id: string; deadline: string; prompt: Prompt}[];
  finale: Finale | null;
  gallery: (Player & {id: string; day: number | null})[];
  cases: {id: string; kind: "mission" | "note" | "photo" | "comment" | "final_note"; content: Prompt; reason: string}[] | null;
  warnings: string[];
  hidden_photos: string[];
  day: number; cutoff: string; score: number; sent_note: boolean;
  received_notes: DailyNote[]; sent_notes: DailyNote[];
  received: Mission[]; sent: Mission[]; next_attempt: number | null;
  choices: Record<string, Prompt>; suggestion: string | null;
};
export type Dashboard = {
  play: Play | null;
  settings: Settings;
  state: "lobby" | "scheduled" | "active" | "ended";
  members: (Player & { id: string; role: "host" | "nominee" | "moderator" | "player" })[];
  recipient: (Player & { wishlist: string }) | null;
  me: string; invite: string | null; wishlist: string;
};
export type Credentials = { session: string; recovery: string | null };
export type Account = {
  username: string; needs_password: boolean;
  rooms: {room_id: string; code: string; nickname: string; start_date: string}[];
};
export type Intent = "join" | "create" | null;

export function destination(intent: Intent, ordinaryLogin: boolean, rooms: Account["rooms"]) {
  if (intent) return intent;
  return ordinaryLogin && rooms.length === 1 ? "room" : "rooms";
}

export async function request<T>(path: string, body?: object, token?: string, roomId?: string, signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(body instanceof Blob ? 60000 : 12000);
  const response = await fetch(apiUrl("/api/" + path), {
    method: body ? "POST" : "GET",
    headers: {
      ...(token && { Authorization: "Bearer " + token }),
      ...(roomId && { "X-Room-Id": roomId }),
      ...(body && { "Content-Type": body instanceof Blob ? "application/octet-stream" : "application/json" }),
    },
    body: body instanceof Blob ? body : JSON.stringify(body),
    cache: "no-store",
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
  if (response.status === 204) return undefined as T;
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || "unavailable");
  return result;
}

export async function loadJarNotes(readPage: (page: number) => Promise<ReceivedNotePage>) {
  const first = await readPage(1);
  const notes = [...first.notes];
  // Keep the existing page size and limit concurrent requests in large rooms.
  const batchSize = 4;
  for (let page = 2; page <= first.pages; page += batchSize) {
    const batch = await Promise.all(Array.from({length: Math.min(batchSize, first.pages - page + 1)},
      (_, index) => readPage(page + index)));
    batch.forEach((result, index) => {
      if (result.page !== page + index || result.count !== first.count || result.pages !== first.pages) {
        throw new Error("jar inbox changed while loading");
      }
      notes.push(...result.notes);
    });
  }
  const ids = new Set(notes.map(note => note.final_id ? `final:${note.final_id}` : String(note.day)));
  if (notes.length !== first.count || ids.size !== first.count) throw new Error("incomplete jar inbox");
  return notes.reverse();
}

export function invitation(value: string) {
  const input = value.trim();
  if (/^[a-z0-9]{6}$/i.test(input)) return input.toUpperCase();
  const fragment = input.split("#")[1];
  const token = new URLSearchParams(fragment).get("invite");
  if (token && /^[a-z0-9]{6}$/i.test(token)) return token.toUpperCase();
  if (token && /^[a-zA-Z0-9_-]{43}$/.test(token)) return token;
  throw new Error("invalid_link");
}

export function checkPassword(password: string, confirmation: string) {
  const size = Array.from(password).length;
  if (size < 8 || size > 1024) throw new Error("length");
  if (password !== confirmation) throw new Error("mismatch");
}

// P1 kept credentials in the original tab. Preserve access during password setup.
export function restoreSession() {
  return sessionStorage.getItem("session") ?? localStorage.getItem("session") ?? undefined;
}

export function storeSession(value?: string) {
  const legacy = sessionStorage.getItem("session");
  sessionStorage.removeItem("session");
  if (value) localStorage.setItem("session", value);
  else if (!legacy || localStorage.getItem("session") === legacy) localStorage.removeItem("session");
}
