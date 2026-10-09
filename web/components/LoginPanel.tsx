"use client";

import { useState } from "react";

const PROVIDERS = [
  { key: "kakao", label: "카카오로 계속하기", mark: "K", cls: "bg-[#FEE500] text-black/85" },
  { key: "naver", label: "네이버로 계속하기", mark: "N", cls: "bg-[#03C75A] text-white" },
  { key: "google", label: "Google로 계속하기", mark: "G", cls: "border border-border bg-bg text-text" },
];

/**
 * 로그인 안내 + 소셜 버튼 (LoginSheet / DeskLogin).
 * OAuth 앱키를 아직 발급받지 않아 버튼은 '준비 중' 안내만 띄운다. 키가 생기면 여기서 리다이렉트한다.
 */
export function LoginPanel() {
  const [notice, setNotice] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <span className="flex items-center gap-2 text-[15px] font-bold">
          <span className="h-2.5 w-2.5 rounded-full bg-point" aria-hidden />
          오늘의 법
        </span>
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
            onClick={() => setNotice(`${p.label.replace("로 계속하기", "")} 로그인은 준비 중이에요. 곧 열릴 예정이에요.`)}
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
