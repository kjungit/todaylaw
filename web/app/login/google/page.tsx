"use client";

import { Suspense } from "react";

import { SocialCallback } from "@/components/SocialCallback";

/** 구글 로그인 콜백 (/login/google?code=…&state=…). */
export default function GoogleCallbackPage() {
  return (
    <Suspense fallback={<p className="px-6 py-16 text-center text-[15px] text-muted">구글 로그인 처리 중…</p>}>
      <SocialCallback provider="google" label="구글" />
    </Suspense>
  );
}
