"use client";

import { RefreshCw } from "lucide-react";

/** 에러 (StateError 보드). */
export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="flex justify-center">
      <main className="flex min-h-dvh w-full max-w-feed flex-col border-border md:border-x">
        <section role="alert" className="flex flex-1 flex-col items-center justify-center gap-2.5 px-8 pb-20 text-center">
          <span className="flex h-14 w-14 items-center justify-center rounded-full bg-sunken text-muted">
            <RefreshCw className="h-6 w-6" strokeWidth={1.8} />
          </span>
          <h1 className="mt-2 text-[18px] font-bold">불러오지 못했습니다</h1>
          <p className="text-[14px] text-muted">
            네트워크 상태를 확인하고
            <br />
            다시 시도해 주세요
          </p>
          <button
            type="button"
            onClick={reset}
            className="mt-3 h-11 rounded-full bg-text px-6 text-[14px] font-bold text-bg"
          >
            다시 시도
          </button>
        </section>
      </main>
      <div className="hidden w-[340px] shrink-0 xl:block" />
    </div>
  );
}
