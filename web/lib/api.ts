import { requireProdEnv } from "@/lib/env";

// 리터럴 참조여야 브라우저 번들에 인라인된다 (lib/env.ts 주석)
const BASE = requireProdEnv(
  "NEXT_PUBLIC_API_BASE",
  process.env.NEXT_PUBLIC_API_BASE,
  "http://localhost:8000",
).replace(/\/$/, "");

/** API 가 멈춰도 화면이 Vercel 함수 타임아웃까지 매달리지 않게. 정상 응답은 수백 ms 다. */
const TIMEOUT_MS = 8000;

/** 모든 API fetch 에 붙는 캐시 태그. 배치가 끝나면 /api/revalidate 가 이 태그를 무효화한다. */
export const API_CACHE_TAG = "api";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type FetchOptions = RequestInit & {
  /** ISR 재검증 주기(초). 데이터가 하루 1~2회만 바뀌므로 기본 1시간. */
  revalidate?: number | false;
};

export async function api<T>(path: string, options: FetchOptions = {}): Promise<T> {
  const { revalidate = 3600, ...init } = options;
  const res = await fetch(`${BASE}${path}`, {
    signal: AbortSignal.timeout(TIMEOUT_MS),
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
    ...(revalidate === false
      ? { cache: "no-store" }
      : { next: { revalidate, tags: [API_CACHE_TAG] } }),
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* 본문이 JSON 이 아닐 수 있다 */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

/** 서버 컴포넌트에서 실패를 화면 전체 에러로 번지지 않게 감싼다. */
export async function apiSafe<T>(path: string, fallback: T, options?: FetchOptions): Promise<T> {
  try {
    return await api<T>(path, options);
  } catch {
    return fallback;
  }
}

/**
 * 상세 화면용 — 없는 항목(404 · 잘못된 id 422)만 `null` 로 돌려주고, 그 밖의 실패는 던진다.
 * `apiSafe` 로 감싸면 API 장애가 "없는 페이지 + noindex" 로 보이고 ISR 에 그대로 캐시된다.
 * 던지면 error.tsx 가 보이고 캐시되지 않는다.
 */
export async function apiOrNull<T>(path: string, options?: FetchOptions): Promise<T | null> {
  try {
    return await api<T>(path, options);
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 422)) return null;
    throw e;
  }
}

export { BASE as API_BASE };
