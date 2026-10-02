import { Suspense } from "react";

import { BillPost } from "@/components/feed/BillPost";
import { AsideCard, Columns } from "@/components/feed/Columns";
import { FeedHeader } from "@/components/feed/FeedHeader";
import { PeriodChips } from "@/components/Nav";
import { apiSafe } from "@/lib/api";
import { formatDayHeader } from "@/lib/format";
import { partyColor } from "@/lib/party";
import { BILL_PERIODS, type BillPeriod } from "@/lib/periods";
import type { BillItem, DateGroup } from "@/lib/types";

export const revalidate = 3600;
export const metadata = { title: "발의 법안" };

/** 발의 피드 — 작성자 자리에 대표발의자, 정당색 테두리. */
export default async function BillsPage({
  searchParams,
}: {
  searchParams: Promise<{ period?: string }>;
}) {
  const params = await searchParams;
  const period: BillPeriod = BILL_PERIODS.some((p) => p.value === params.period)
    ? (params.period as BillPeriod)
    : "week";

  const groups = await apiSafe<DateGroup[]>(`/api/bills/grouped?period=${period}`, []);
  const items = groups.flatMap((g) => g.items as BillItem[]);
  const label = BILL_PERIODS.find((p) => p.value === period)?.label ?? "이번 주";

  const aside = (
    <>
      <AsideCard title={`정당별 대표발의 · ${label}`}>
        <PartyBreakdown items={items} />
      </AsideCard>
      <AsideCard title="위원회">
        <Committees items={items} />
      </AsideCard>
    </>
  );

  return (
    <Columns aside={aside}>
      <FeedHeader active="bills" title={`${label} 발의된 법안`} subtitle={`${items.length}건`} />
      <div className="border-b border-border px-4 py-2.5">
        <Suspense fallback={null}>
          <PeriodChips period={period} />
        </Suspense>
      </div>

      {groups.length === 0 ? (
        <p className="px-6 py-16 text-center text-body-lg text-muted">
          해당 기간에 발의된 법안이 없습니다.
        </p>
      ) : (
        groups.map((group) => (
          <section key={group.date}>
            <h2 className="sticky top-[49px] z-10 border-b border-border bg-sunken/90 px-4 py-1.5 text-caption font-bold backdrop-blur">
              <time dateTime={group.date}>{formatDayHeader(group.date)}</time>
              <span className="tnum ml-2 font-medium text-muted">{group.count}건</span>
            </h2>
            {(group.items as BillItem[]).map((item) => (
              <BillPost key={item.fact.bill_id} item={item} />
            ))}
          </section>
        ))
      )}
    </Columns>
  );
}

function PartyBreakdown({ items }: { items: BillItem[] }) {
  const counts = new Map<string, number>();
  for (const item of items) {
    const key = item.lead?.party ?? item.fact.proposer_kind ?? "기타";
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const rows = [...counts.entries()].sort((a, b) => b[1] - a[1]);
  const total = items.length || 1;
  if (rows.length === 0) return <p className="text-body text-muted">발의된 법안이 없습니다.</p>;
  return (
    <>
      <div className="flex h-2.5 overflow-hidden rounded-full">
        {rows.map(([party, n]) => (
          <div
            key={party}
            style={{ width: `${(n / total) * 100}%`, backgroundColor: partyColor(party) }}
            title={`${party} ${n}건`}
          />
        ))}
      </div>
      <ul className="mt-3 space-y-1.5">
        {rows.map(([party, n]) => (
          <li key={party} className="flex items-center gap-2 text-caption">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: partyColor(party) }} />
            {party}
            <span className="tnum ml-auto font-semibold">{n}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function Committees({ items }: { items: BillItem[] }) {
  const counts = new Map<string, number>();
  for (const item of items) {
    const key = item.fact.committee ?? "회부 전";
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const rows = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8);
  return (
    <ul className="space-y-1.5">
      {rows.map(([name, n]) => (
        <li key={name} className="flex text-caption">
          <span className="truncate">{name}</span>
          <span className="tnum ml-auto pl-2 font-semibold">{n}</span>
        </li>
      ))}
    </ul>
  );
}
