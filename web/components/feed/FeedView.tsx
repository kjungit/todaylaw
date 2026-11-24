"use client";

import { GalleryVertical, List } from "lucide-react";

import { setFeedView, useFeedView, type FeedView } from "@/lib/feed-view";
import { cn } from "@/lib/utils";

/**
 * 서버가 그린 두 트리(카드 · 리스트) 중 선택된 쪽만 붙인다.
 * 둘 다 RSC 페이로드에 실리지만 DOM 에는 하나만 — 전환이 즉시고 재요청이 없다.
 */
export function FeedViewSwitch({
  card,
  list,
  note,
}: {
  card: React.ReactNode;
  list: React.ReactNode;
  /** 카드 보기 맨 아래 한 번만 — 카드마다 반복하던 출처·AI 안내 */
  note?: string;
}) {
  const view = useFeedView();
  if (view === "list") return <>{list}</>;
  // 색 면 카드(시행 파랑 · 발의 초록)를 흰 바탕에. 모바일 1열 → md 이상 2열
  // (컬럼 860 에서 카드 ~410 — 3열은 글이 너무 좁아진다). 묶음처럼 한 줄을 다 쓰는 항목은 FullRow.
  return (
    <div
      className={cn(
        "grid grid-cols-1 gap-y-6 p-3 md:grid-cols-2 md:gap-x-4 md:p-4",
        // 카드 위 구분선(SummaryCard)은 첫 줄에서만 숨긴다 — 1열은 첫 칸, 2열은 앞의 두 칸
        "[&>*:first-child]:before:hidden md:[&>*:nth-child(2)]:before:hidden",
      )}
    >
      {card}
      {note && <p className="col-span-full px-1 text-[12px] text-muted">{note}</p>}
    </div>
  );
}

/** 카드 격자에서 한 줄을 통째로 쓰는 항목(묶음 게시물 등). */
export function FullRow({ children }: { children: React.ReactNode }) {
  return (
    <div className="overflow-hidden rounded-[24px] bg-sunken md:col-span-full [&>article]:border-b-0">
      {children}
    </div>
  );
}

const OPTIONS: { key: FeedView; label: string; Icon: typeof List }[] = [
  { key: "card", label: "카드로 보기", Icon: GalleryVertical },
  { key: "list", label: "리스트로 보기", Icon: List },
];

/** 카드 / 리스트 전환 — 날짜 막대 오른쪽에 붙는 작은 세그먼트. */
export function FeedViewToggle() {
  const view = useFeedView();
  return (
    <span className="inline-flex h-8 items-center rounded-full border border-border p-0.5" role="group" aria-label="보기 방식">
      {OPTIONS.map(({ key, label, Icon }) => {
        const on = view === key;
        return (
          <button
            key={key}
            type="button"
            onClick={() => setFeedView(key)}
            aria-pressed={on}
            aria-label={label}
            title={label}
            className={cn(
              "flex h-7 w-8 items-center justify-center rounded-full transition-colors",
              on ? "bg-text text-bg" : "text-muted hover:bg-sunken",
            )}
          >
            <Icon className="h-4 w-4" strokeWidth={2} />
          </button>
        );
      })}
    </span>
  );
}
