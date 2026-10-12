import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";

/**
 * 목록 페이지 나눔.
 * 카드 1장이 HTML 로 6~7KB 라, 하루 수백 건이 몰린 날이나 한 달치 발의 법안을 한 화면에 다 그리면
 * 페이지가 MB 단위가 된다 (2026-10-12 측정: 이번 달 발의 146건 1.1MB, 공포 627행 비교표 1.4MB).
 */
export const PAGE_SIZE = 40;

/** `?page=` 값 → 1 이상의 정수. 이상한 값은 1. */
export function pageOf(raw: string | string[] | undefined): number {
  const n = Number(Array.isArray(raw) ? raw[0] : raw);
  return Number.isInteger(n) && n > 1 ? n : 1;
}

export function pageCount(total: number, size = PAGE_SIZE): number {
  return Math.max(1, Math.ceil(total / size));
}

/** 이전 · 쪽수 · 다음. 한 쪽뿐이면 그리지 않는다. */
export function Pager({
  page,
  total,
  href,
  size = PAGE_SIZE,
}: {
  page: number;
  total: number;
  href: (page: number) => string;
  size?: number;
}) {
  const pages = pageCount(total, size);
  if (pages <= 1) return null;
  const nextCount = Math.min(size, total - page * size);
  const link = "flex h-11 items-center gap-1 rounded-full px-3 text-[14px] font-semibold hover:bg-sunken";
  return (
    <nav aria-label="페이지" className="grid grid-cols-3 items-center border-b border-border px-2 py-2">
      {page > 1 ? (
        <Link href={href(page - 1)} className={`${link} justify-self-start text-muted`}>
          <ChevronLeft className="h-4 w-4" strokeWidth={2} />
          이전
        </Link>
      ) : (
        <span />
      )}
      <span className="tnum text-center text-[13px] text-muted">
        {page} / {pages}
      </span>
      {page < pages ? (
        <Link href={href(page + 1)} className={`${link} justify-self-end text-point`}>
          다음 {nextCount}건
          <ChevronRight className="h-4 w-4" strokeWidth={2} />
        </Link>
      ) : (
        <span />
      )}
    </nav>
  );
}
