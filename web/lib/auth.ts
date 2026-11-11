/**
 * 로그인 토큰 관리 (브라우저 전용).
 *
 * API 와 웹이 다른 도메인이라(쿠키 교차 전송 문제) JWT 를 localStorage 에 두고
 * Authorization 헤더로 보낸다. 토큰 권한은 좋아요/싫어요뿐이다.
 * localStorage 는 막혀 있을 수 있으므로(사생활 보호 모드) 전부 try/catch.
 */

import { useSyncExternalStore } from "react";

import { API_BASE } from "@/lib/api";

const TOKEN_KEY = "auth_token";
const NICK_KEY = "auth_nickname";
const RETURN_KEY = "auth_return_to";
const STATE_KEY = "auth_state";
const ORIGIN_KEY = "auth_origin";

/** 같은 사이트 안의 경로만 복귀 대상으로 인정한다 (`//evil.com` 같은 프로토콜 상대 주소 차단). */
function safeReturnTo(path: string | null | undefined): string {
  if (!path || !/^\/(?!\/)/.test(path) || path.startsWith("/login")) return "/";
  return path;
}

/**
 * 로그인 화면으로 가기 직전의 경로를 남긴다. 로그인은 보던 화면 위에 모달로 뜨는데
 * 클라이언트 라우팅에서는 document.referrer 가 바뀌지 않아 그걸로는 복귀 경로를 알 수 없다.
 */
export function rememberLoginOrigin() {
  try {
    sessionStorage.setItem(ORIGIN_KEY, location.pathname + location.search);
  } catch {
    /* noop — 홈으로 돌아간다 */
  }
}

/** 로그인 버튼을 눌렀을 때 돌아갈 곳. 남겨둔 경로 > referrer > 홈. */
export function loginReturnTo(): string {
  let saved: string | null = null;
  try {
    saved = sessionStorage.getItem(ORIGIN_KEY);
    sessionStorage.removeItem(ORIGIN_KEY);
  } catch {
    /* noop */
  }
  if (saved) return safeReturnTo(saved);
  const ref = document.referrer;
  return safeReturnTo(ref.startsWith(`${location.origin}/`) ? ref.slice(location.origin.length) : null);
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getNickname(): string | null {
  try {
    return localStorage.getItem(NICK_KEY);
  } catch {
    return null;
  }
}

export function saveLogin(token: string, nickname: string | null) {
  try {
    localStorage.setItem(TOKEN_KEY, token);
    if (nickname) localStorage.setItem(NICK_KEY, nickname);
  } catch {
    /* 저장 못 해도 이번 화면에서는 로그인된 것처럼 동작하지 않는다 — 다시 로그인하면 된다 */
  }
  notifyAuthChange();
}

export function logout() {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(NICK_KEY);
  } catch {
    /* noop */
  }
  notifyAuthChange();
}

/* 로그인 상태 구독 — SideRail·헤더 칩처럼 라우팅 없이도 즉시 바뀌어야 하는 UI 용. */
const AUTH_EVENT = "auth-change";

function notifyAuthChange() {
  try {
    window.dispatchEvent(new Event(AUTH_EVENT));
  } catch {
    /* noop */
  }
}

function subscribeAuth(onChange: () => void): () => void {
  window.addEventListener(AUTH_EVENT, onChange);
  window.addEventListener("storage", onChange); // 다른 탭에서의 로그인/로그아웃
  return () => {
    window.removeEventListener(AUTH_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

/** 로그인 상태 훅. 서버 렌더에서는 항상 비로그인(hydration 불일치 방지). */
export function useAuth(): { loggedIn: boolean; nickname: string | null } {
  const token = useSyncExternalStore(subscribeAuth, getToken, () => null);
  const nickname = useSyncExternalStore(subscribeAuth, getNickname, () => null);
  return { loggedIn: token !== null, nickname };
}

/** Authorization 헤더 (로그인했을 때만). */
export function authHeader(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export type SocialProvider = "kakao" | "google";

/**
 * 콘솔에 등록한 Redirect URI 와 한 글자라도 다르면 공급자가 거부한다(카카오 KOE006 등).
 * 기본값은 현재 도메인 + /login/{provider} 지만, 콘솔 등록값과 맞춰야 할 때
 * env 로 고정할 수 있다. 인가 요청과 코드 교환이 반드시 같은 값을 써야 하므로
 * 둘 다 이 함수를 거친다. (NEXT_PUBLIC_* 는 빌드 시점 인라인이라 리터럴로 참조)
 */
export function socialRedirectUri(provider: SocialProvider): string {
  const override =
    provider === "kakao"
      ? process.env.NEXT_PUBLIC_KAKAO_REDIRECT_URI
      : process.env.NEXT_PUBLIC_GOOGLE_REDIRECT_URI;
  return override || `${location.origin}/login/${provider}`;
}

/** 공급자 인가 화면으로 보낸다. 돌아올 곳과 CSRF 방지용 state 를 남겨 둔다. */
export async function startSocialLogin(provider: SocialProvider, returnTo: string): Promise<void> {
  const state = crypto.randomUUID();
  try {
    sessionStorage.setItem(STATE_KEY, state);
    sessionStorage.setItem(RETURN_KEY, returnTo);
  } catch {
    /* state 검증은 콜백에서 저장 실패를 감안한다 */
  }
  const redirectUri = socialRedirectUri(provider);
  const res = await fetch(
    `${API_BASE}/api/auth/${provider}/login-url?redirect_uri=${encodeURIComponent(redirectUri)}&state=${state}`,
  );
  if (!res.ok) throw new Error(String(res.status));
  const { url } = (await res.json()) as { url: string };
  location.href = url;
}

/** 콜백 페이지가 쓰는 값들. state 가 안 맞으면 null — 로그인 중단. */
export function popLoginState(): { state: string | null; returnTo: string } {
  let state: string | null = null;
  let returnTo = "/";
  try {
    state = sessionStorage.getItem(STATE_KEY);
    returnTo = safeReturnTo(sessionStorage.getItem(RETURN_KEY));
    sessionStorage.removeItem(STATE_KEY);
    sessionStorage.removeItem(RETURN_KEY);
  } catch {
    /* noop */
  }
  return { state, returnTo };
}
