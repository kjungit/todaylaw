"use client";

import { GalleryVertical, List } from "lucide-react";

import { setFeedView, useFeedView, type FeedView } from "@/lib/feed-view";
import { cn } from "@/lib/utils";

/**
 * 서버가 그린 두 트리(카드 · 리스트) 중 선택된 쪽만 붙인다.
 * 둘 다 RSC 페이로드에 실리지만 DOM 에는 하나만 — 전환이 즉시고 재요청이 없다.
 */
export function FeedViewSwitch({ card, list }: { card: React.ReactNode; list: React.ReactNode }) {
  const view = useFeedView();
  if (view === "list") return <>{list}</>;
  // 모바일 1열 → md 2열 → xl 3열. 묶음·빈 줄처럼 한 줄을 다 써야 하는 항목은 md:col-span-full 로 감싼다.
  return <div className="grid grid-cols-1 md:grid-cols-2 md:gap-x-3 md:px-3 md:pt-3 xl:grid-cols-3">{card}</div>;
}

/** 카드 격자에서 한 줄을 통째로 쓰는 항목(묶음 게시물 등). */
export function FullRow({ children }: { children: React.ReactNode }) {
  return <div className="md:col-span-full">{children}</div>;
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
