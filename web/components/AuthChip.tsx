"use client";

import Link from "next/link";

import { rememberLoginOrigin, useAuth } from "@/lib/auth";

/**
 * 모바일 홈 헤더 왼쪽 칩 — 비로그인 [로그인], 로그인 후에는 닉네임 첫 글자 → 마이페이지.
 * 서버 렌더는 항상 비로그인 모양이고 hydration 후 상태에 맞게 바뀐다.
 */
export function AuthChip() {
  const { loggedIn, nickname } = useAuth();

  if (loggedIn) {
    return (
      <Link
        href="/me"
        aria-label="마이페이지"
        className="flex h-8 w-8 items-center justify-center rounded-full bg-text text-[14px] font-bold text-bg"
      >
        {(nickname ?? "나").slice(0, 1)}
      </Link>
    );
  }
  return (
    <Link
      href="/login"
      onClick={rememberLoginOrigin}
      className="flex h-8 items-center rounded-full border border-border px-3 text-[13px] font-semibold"
    >
      로그인
    </Link>
  );
}
