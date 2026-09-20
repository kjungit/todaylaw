const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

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
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
    ...(revalidate === false ? { cache: "no-store" } : { next: { revalidate } }),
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

export { BASE as API_BASE };
