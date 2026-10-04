import { apiSafe } from "@/lib/api";
import type { SyncHealth } from "@/lib/types";

export function getHealth(): Promise<SyncHealth | null> {
  return apiSafe<SyncHealth | null>("/api/health/sync", null, { revalidate: 300 });
}

/** 가장 최근에 끝난 수집 시각. */
export function lastSync(health: SyncHealth | null): Date | null {
  const latest = health?.runs
    .map((r) => r.finished_at)
    .filter((v): v is string => !!v)
    .sort()
    .at(-1);
  return latest ? new Date(latest) : null;
}

/** `2026-10-04 06:12` (한국 시간) */
export function formatStamp(d: Date): string {
  const parts = new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(d);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")} ${get("hour")}:${get("minute")}`;
}

/** `10월 2일 06:12` */
export function formatStampShort(d: Date): string {
  const s = formatStamp(d);
  return `${Number(s.slice(5, 7))}월 ${Number(s.slice(8, 10))}일 ${s.slice(11)}`;
}
