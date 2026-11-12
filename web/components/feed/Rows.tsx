import { ChevronDown, ChevronRight } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

/**
 * 헤더 아래 붙는 날짜 막대. `top` 은 헤더 높이 — 탭 없음 52, 탭 있음 100.
 */
export function StickyBar({
  left,
  right,
  tools,
  top = 52,
  className,
}: {
  left: React.ReactNode;
  right?: React.ReactNode;
  /** 오른쪽 끝의 버튼류 (카드/리스트 전환 등) */
  tools?: React.ReactNode;
  top?: 0 | 52 | 100;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "sticky z-10 flex items-center justify-between gap-3 border-b border-border bg-bg/90 px-4 py-2 backdrop-blur",
        top === 0 ? "top-0" : top === 52 ? "top-[52px]" : "top-[100px]",
        className,
      )}
    >
      <span className="min-w-0">{left}</span>
      {(right || tools) && (
        <span className="flex shrink-0 items-center gap-2.5 text-[13px] text-muted">
          {right}
          {tools}
        </span>
      )}
    </div>
  );
}

/** 포인트색 링크 줄 — "캘린더로 보기", "N건 더 보기". */
export function AccentRow({
  href,
  icon,
  children,
  indent = false,
}: {
  href: string;
  icon?: React.ReactNode;
  children: React.ReactNode;
  /** 피드 본문 들여쓰기(아바타 폭)에 맞춘다 */
  indent?: boolean;
}) {
  return (
    <Link
      href={href}
      className={cn(
        "flex min-h-[52px] items-center gap-3 border-b border-border px-4 text-[14px] font-semibold text-point hover:bg-sunken/60",
        indent && "pl-4",
      )}
    >
      {indent ? (
        <span className="flex w-10 justify-center">
          <ChevronDown className="h-4 w-4" strokeWidth={2} />
        </span>
      ) : (
        icon
      )}
      {children}
    </Link>
  );
}

/** 다가오는 날짜 줄 — "10월 7일 (수) / 3일 후 시행 · 5건 ›". */
export function UpcomingRow({
  href,
  title,
  sub,
  count,
}: {
  href: string;
  title: string;
  sub: string;
  count: number;
}) {
  return (
    <Link
      href={href}
      className="flex min-h-[56px] items-center justify-between border-b border-border px-4 hover:bg-sunken/60"
    >
      <span className="flex flex-col">
        <span className="text-[15px] font-bold">{title}</span>
        <span className="text-[12px] text-muted">{sub}</span>
      </span>
      <span className="tnum flex items-center gap-1 text-[14px] text-muted">
        {count}건
        <ChevronRight className="h-4 w-4" strokeWidth={2} />
      </span>
    </Link>
  );
}
