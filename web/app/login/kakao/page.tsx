"use client";

/**
 * 카카오 로그인 콜백 (/login/kakao?code=…&state=…).
 * 카카오가 준 code 를 API 로 보내 JWT 를 받고, 로그인 전에 보던 화면으로 돌아간다.
 * code 는 1회용·10분 유효라서 이 페이지는 머무는 화면이 아니다.
 */

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { API_BASE } from "@/lib/api";
import { kakaoRedirectUri, popLoginState, saveLogin } from "@/lib/auth";

function KakaoCallback() {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const ran = useRef(false); // StrictMode 이중 실행 방지 — code 는 1회용이다

  useEffect(() => {
    if (ran.current) return;
    ran.current = true;

    const code = params.get("code");
    const state = params.get("state");
    const { state: saved, returnTo } = popLoginState();

    if (!code || params.get("error")) {
      setError("카카오 로그인이 취소됐거나 실패했어요.");
      return;
    }
    // state 불일치 = 우리가 시작한 로그인이 아니다 (CSRF). 저장 실패(saved=null)는 통과시킨다.
    if (saved !== null && state !== saved) {
      setError("로그인 요청이 올바르지 않아요. 다시 시도해 주세요.");
      return;
    }

    (async () => {
      try {
        const res = await fetch(`${API_BASE}/api/auth/kakao`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, redirect_uri: kakaoRedirectUri() }),
        });
        if (!res.ok) throw new Error(String(res.status));
        const body = (await res.json()) as { token: string; nickname: string | null };
        saveLogin(body.token, body.nickname);
        router.replace(returnTo);
      } catch {
        setError("로그인 처리에 실패했어요. 잠시 후 다시 시도해 주세요.");
      }
    })();
  }, [params, router]);

  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 px-6 text-center">
      {error ? (
        <>
          <p className="text-[16px] font-bold">{error}</p>
          <a href="/login" className="text-[14px] font-semibold text-point underline-offset-2 hover:underline">
            로그인 화면으로 돌아가기
          </a>
        </>
      ) : (
        <p className="text-[15px] text-muted">카카오 로그인 처리 중…</p>
      )}
    </div>
  );
}

export default function KakaoCallbackPage() {
  return (
    <Suspense fallback={<p className="px-6 py-16 text-center text-[15px] text-muted">카카오 로그인 처리 중…</p>}>
      <KakaoCallback />
    </Suspense>
  );
}
