"use client";

import Link from "next/link";
import { useState } from "react";

import { loginReturnTo, logout, startSocialLogin, useAuth, type SocialProvider } from "@/lib/auth";

const PROVIDERS: { key: SocialProvider; label: string; mark: string; cls: string }[] = [
  { key: "kakao", label: "카카오로 계속하기", mark: "K", cls: "bg-[#FEE500] text-black/85" },
  { key: "google", label: "Google로 계속하기", mark: "G", cls: "border border-border bg-bg text-text" },
];

/**
 * 로그인 안내 + 소셜 버튼 (LoginSheet / DeskLogin).
 * 카카오·구글만 받는다 — 두 개로 사실상 전 사용자가 커버되고, 공급자마다 심사·콘솔 관리 비용이 든다.
 */
export function LoginPanel() {
  const [notice, setNotice] = useState<string | null>(null);
  const { loggedIn, nickname } = useAuth();
  const me = loggedIn ? (nickname ?? "로그인된 사용자") : null;

  async function onClick(key: SocialProvider) {
    try {
      // 로그인 전 보던 화면으로 돌아간다 — 로그인 화면 자체로는 돌아가지 않는다
      await startSocialLogin(key, loginReturnTo());
    } catch {
      // 키 미설정(503)도 여기로 온다
      setNotice("로그인 서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.");
    }
  }

  if (me) {
    return (
      <div className="flex flex-col gap-4">
        <h2 className="text-[22px] font-bold leading-[1.4] tracking-[-0.03em]">
          {me}님, 이미 로그인돼 있어요
        </h2>
        <p className="text-[14px] text-muted">반응(좋아요/싫어요)을 바로 남길 수 있어요.</p>
        <Link
          href="/me"
          className="flex h-[48px] items-center justify-center rounded-xl bg-text text-[15px] font-bold text-bg hover:opacity-90"
        >
          마이페이지로
        </Link>
        <button
          type="button"
          onClick={logout}
          className="flex h-[48px] items-center justify-center rounded-xl border border-border text-[15px] font-bold hover:bg-sunken"
        >
          로그아웃
        </button>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        {/* 사이드바와 같은 로고 — 라이트/다크 이미지를 테마에 따라 교체 */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/images/logo-light.png" alt="오늘의 법" className="h-8 w-auto self-start dark:hidden" />
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/images/logo-dark.png" alt="오늘의 법" className="hidden h-8 w-auto self-start dark:inline" />
        <h2 className="text-[22px] font-bold leading-[1.4] tracking-[-0.03em]">
          로그인하고
          <br />
          반응과 관심 키워드를 남겨보세요
        </h2>
        <p className="text-[14px] text-muted">
          법령 조회는 로그인 없이도 모두 가능해요. 로그인 후에는 보던 화면으로 돌아가요.
        </p>
      </div>
      <div className="flex flex-col gap-2.5">
        {PROVIDERS.map((p) => (
          <button
            key={p.key}
            type="button"
            onClick={() => onClick(p.key)}
            className={`relative flex h-[52px] items-center justify-center rounded-xl text-[15px] font-bold ${p.cls}`}
          >
            <span className="absolute left-4 flex h-[22px] w-[22px] items-center justify-center rounded-md text-[13px] font-extrabold">
              {p.mark}
            </span>
            {p.label}
          </button>
        ))}
      </div>
      <p role="status" aria-live="polite" className="min-h-[18px] text-center text-[13px] font-semibold text-point">
        {notice}
      </p>
      <p className="-mt-3 text-center text-[12px] text-muted">
        계속하면{" "}
        <a href="/terms" className="text-text underline-offset-2 hover:underline">
          이용약관
        </a>
        과{" "}
        <a href="/privacy" className="text-text underline-offset-2 hover:underline">
          개인정보 처리방침
        </a>
        에 동의하는 것으로 봅니다. 만 14세 이상만 가입할 수 있어요.
      </p>
    </div>
  );
}
