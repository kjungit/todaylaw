"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

import { BILL_PERIODS, type BillPeriod } from "@/lib/periods";

/**
 * 발의 법안 페이지의 기간 칩 (가로 스크롤).
 *
 * v3 에서 홈은 '오늘 시행' 단일 축이 되었고, 발의는 부가 기능으로 별도 페이지에 둔다.
 * 그래서 발의/시행 세그먼트는 없앴다.
 */
export function PeriodChips({ period }: { period: BillPeriod }) {
  const pathname = usePathname();
  const params = useSearchParams();

  return (
    <nav aria-label="기간" className="-mx-4 overflow-x-auto px-4">
      <ul className="flex gap-2 pb-1">
        {BILL_PERIODS.map((item) => {
          const next = new URLSearchParams(params);
          next.set("period", item.value);
          const active = period === item.value;
          return (
            <li key={item.value}>
              <Link
                href={`${pathname}?${next}`}
                aria-current={active ? "page" : undefined}
                className={`inline-flex min-h-[40px] shrink-0 items-center rounded-full border px-4 text-caption ${
                  active
                    ? "border-brand bg-brand-soft text-text"
                    : "border-border text-muted hover:text-text"
                }`}
              >
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
