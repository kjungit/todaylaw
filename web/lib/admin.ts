/**
 * 관리자 페이지 공용 fetch — 토큰을 붙이고, 401(만료)·403(관리자 아님)을 한곳에서 처리한다.
 * 데이터는 항상 최신이어야 하므로 캐시하지 않는다.
 */

import { API_BASE } from "@/lib/api";
import { authHeader, logout } from "@/lib/auth";

export class AdminError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function adminFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...authHeader(), ...init.headers },
  });
  if (res.status === 401) {
    logout();
    if (typeof location !== "undefined") location.replace("/login");
    throw new AdminError(401, "로그인이 필요해요.");
  }
  if (!res.ok) {
    let detail = "요청이 실패했어요.";
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* 본문이 JSON 이 아닐 수 있다 */
    }
    throw new AdminError(res.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** `11/13 08:02` (한국 시간) */
export function stamp(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  })
    .format(d)
    .replace(/\. /g, "/")
    .replace(/\.$/, "")
    .replace(/\/(\d\d:\d\d)$/, " $1");
}

export const CHANNEL_LABEL: Record<string, string> = {
  telegram: "텔레그램",
  threads: "스레드",
  instagram: "인스타그램",
};
