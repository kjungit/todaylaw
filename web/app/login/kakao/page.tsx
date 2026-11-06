"use client";

import { Suspense } from "react";

import { SocialCallback } from "@/components/SocialCallback";

/** 카카오 로그인 콜백 (/login/kakao?code=…&state=…). */
export default function KakaoCallbackPage() {
  return (
    <Suspense fallback={<p className="px-6 py-16 text-center text-[15px] text-muted">카카오 로그인 처리 중…</p>}>
      <SocialCallback provider="kakao" label="카카오" />
    </Suspense>
  );
}
