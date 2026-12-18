export type Health = { status: "ok"; timestamp: string };

export async function getHealth(): Promise<Health> {
  const response = await fetch("/health", {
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
