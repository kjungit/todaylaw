import { Suspense } from "react";

import { ItemCard } from "@/components/ItemCard";
import { PeriodChips } from "@/components/Nav";
import { apiSafe } from "@/lib/api";
import { formatDayHeader } from "@/lib/format";
import { BILL_PERIODS, type BillPeriod } from "@/lib/periods";
import type { DateGroup } from "@/lib/types";

export const revalidate = 3600;
export const metadata = { title: "발의 법안" };

/**
 * 발의된 법안 — 부가 기능이라 홈에서 분리했다 (docs/06 4절).
 * 시행과 동등한 탭으로 두면 메인이 흐려진다.
 */
export default async function BillsPage({
  searchParams,
}: {
  searchParams: Promise<{ period?: string }>;
}) {
  const params = await searchParams;
  const period: BillPeriod = BILL_PERIODS.some((p) => p.value === params.period)
    ? (params.period as BillPeriod)
    : "today";

  const groups = await apiSafe<DateGroup[]>(`/api/bills/grouped?period=${period}`, []);
  const total = groups.reduce((sum, g) => sum + g.count, 0);
  const label = BILL_PERIODS.find((p) => p.value === period)?.label ?? "오늘";

  return (
    <>
      <div className="flex items-baseline gap-3">
        <h1 className="text-display sm:text-display-lg">{label} 발의된 법안</h1>
        <p className="tnum text-caption text-muted">총 {total}건</p>
      </div>

      <div className="mt-4">
        <Suspense fallback={null}>
          <PeriodChips period={period} />
        </Suspense>
      </div>

      {groups.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-border px-6 py-12 text-center">
          <p className="text-body-lg text-muted">해당 기간에 발의된 법안이 없습니다.</p>
        </div>
      ) : (
        <div className="mt-6 space-y-10">
          {groups.map((group) => (
            <section key={group.date}>
              <h2 className="text-title text-muted">
                <time dateTime={group.date}>{formatDayHeader(group.date)}</time>
                <span className="tnum ml-2 text-caption">{group.count}건</span>
              </h2>
              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                {group.items.map((item, i) => (
                  <ItemCard key={i} item={item} />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </>
  );
}
