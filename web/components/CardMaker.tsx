"use client";

import { Download, Share } from "lucide-react";
import { useState } from "react";

import { downloadImages, shareImages } from "@/lib/share";
import { cn } from "@/lib/utils";

const OPTIONS = [
  { key: "multi", title: (n: number) => `카드뉴스 ${n}장`, sub: "인스타그램 캐러셀용" },
  { key: "single", title: () => "요약 1장", sub: "카카오톡 · 문자 · 스토리용" },
] as const;

/** 카드뉴스 만들기 (CardMaker / DeskCardMaker) — 여러 장(법령 4 · 의안 3) / 1장 고르고 저장·공유. */
export function CardMaker({
  cards,
  summary,
  fileBase,
  title,
}: {
  cards: string[];
  summary: string;
  fileBase: string;
  title: string;
}) {
  const [pick, setPick] = useState<"multi" | "single">("multi");
  const [busy, setBusy] = useState(false);
  const paths = pick === "multi" ? cards : [summary];
  const name = (i: number) => (pick === "multi" ? `${fileBase}_${i + 1}.png` : `${fileBase}_요약.png`);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="grid grid-cols-2 gap-2.5">
        {OPTIONS.map((o) => {
          const on = o.key === pick;
          return (
            <button
              key={o.key}
              type="button"
              onClick={() => setPick(o.key)}
              aria-pressed={on}
              className={cn(
                "flex min-h-[76px] flex-col items-start gap-1 rounded-[14px] border-2 p-3 text-left",
                on ? "border-point" : "border-border",
              )}
            >
              <span className="flex items-center gap-2 text-[15px] font-bold">
                <span
                  className={cn(
                    "flex h-3.5 w-3.5 items-center justify-center rounded-full border-2",
                    on ? "border-point" : "border-border",
                  )}
                >
                  {on && <span className="h-1.5 w-1.5 rounded-full bg-point" />}
                </span>
                {o.title(cards.length)}
              </span>
              <span className="text-[12px] text-muted">{o.sub}</span>
            </button>
          );
        })}
      </div>

      <div className="flex flex-col gap-2.5 rounded-2xl bg-sunken py-4">
        {pick === "multi" ? (
          <>
            <div className="flex gap-2.5 overflow-x-auto px-4 md:flex-wrap md:justify-center">
              {cards.map((src, i) => (
                // eslint-disable-next-line @next/next/no-img-element -- 동적 PNG
                <img
                  key={src}
                  src={src}
                  alt={`카드 ${i + 1} / ${cards.length}`}
                  width={216}
                  height={270}
                  className="h-[270px] w-[216px] shrink-0 rounded-[10px] border border-border bg-bg object-cover"
                />
              ))}
            </div>
            <span className="px-4 text-[12px] text-muted md:hidden">옆으로 넘겨서 {cards.length}장 모두 확인하세요</span>
          </>
        ) : (
          <div className="flex justify-center">
            {/* eslint-disable-next-line @next/next/no-img-element -- 동적 PNG */}
            <img
              src={summary}
              alt="요약 이미지"
              width={240}
              height={300}
              className="h-[300px] w-[240px] rounded-[10px] border border-border bg-bg object-cover"
            />
          </div>
        )}
      </div>

      <p className="text-[12px] leading-relaxed text-muted">
        이미지에는 출처와 면책 문구가 함께 들어가요. PC나 일부 앱 안 브라우저에서는 저장 후 직접 올려 주세요.
      </p>

      <div className="sticky bottom-0 -mx-4 mt-auto flex gap-2 border-t border-border bg-bg px-4 pb-5 pt-3">
        <button
          type="button"
          disabled={busy}
          onClick={() => run(() => downloadImages(paths, name))}
          className="flex h-[50px] flex-1 items-center justify-center gap-1.5 rounded-full border border-border text-[15px] font-bold disabled:opacity-50"
        >
          <Download className="h-[18px] w-[18px]" strokeWidth={2} />
          이미지 저장
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => run(() => shareImages(paths, name, title))}
          className="flex h-[50px] flex-[1.3] items-center justify-center gap-1.5 rounded-full bg-text text-[15px] font-bold text-bg disabled:opacity-50"
        >
          <Share className="h-[18px] w-[18px]" strokeWidth={2} />
          이미지로 공유
        </button>
      </div>
    </>
  );
}
