"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

export type Kind = "law" | "bill";
export type Period = "today" | "week" | "month" | "next_month";

const KINDS: { value: Kind; label: string }[] = [
  { value: "bill", label: "발의된 법" },
  { value: "law", label: "시행되는 법" },
];

const PERIODS: { value: Period; label: string }[] = [
  { value: "today", label: "오늘" },
  { value: "week", label: "이번 주" },
  { value: "month", label: "이번 달" },
  { value: "next_month", label: "다음 달" },
];

/** 유형(발의/시행)은 세그먼트 컨트롤로 확실히 이분한다. */
export function KindSegment({ kind }: { kind: Kind }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  function select(value: Kind) {
    const next = new URLSearchParams(params);
    next.set("kind", value);
    // 발의에는 '다음 달'이 없다 — 법안은 미래에 발의될 수 없다.
    if (value === "bill" && next.get("period") === "next_month") next.set("period", "month");
    router.push(`${pathname}?${next}`);
  }

  return (
    <div
      role="tablist"
      aria-label="유형"
      className="grid grid-cols-2 gap-1 rounded-xl border border-border bg-surface p-1"
    >
      {KINDS.map((item) => (
        <button
          key={item.value}
          role="tab"
          aria-selected={kind === item.value}
          onClick={() => select(item.value)}
          className={`min-h-[44px] rounded-lg text-body transition-colors ${
            kind === item.value ? "bg-brand-soft font-bold text-text" : "text-muted hover:text-text"
          }`}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

/** 기간은 가로 스크롤 칩. 탭 6개를 한 줄에 욱여넣지 않는다. */
export function PeriodChips({ kind, period }: { kind: Kind; period: Period }) {
  const pathname = usePathname();
  const params = useSearchParams();
  const options = kind === "bill" ? PERIODS.filter((p) => p.value !== "next_month") : PERIODS;

  return (
    <nav aria-label="기간" className="-mx-4 overflow-x-auto px-4">
      <ul className="flex gap-2 pb-1">
        {options.map((item) => {
          const next = new URLSearchParams(params);
          next.set("kind", kind);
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
