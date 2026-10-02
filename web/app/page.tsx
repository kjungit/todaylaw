import { CalendarDays, ChevronRight } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { DeptFilter } from "@/components/DeptFilter";
import { BundlePost } from "@/components/feed/BundlePost";
import { AsideCard, Columns } from "@/components/feed/Columns";
import { FeedHeader } from "@/components/feed/FeedHeader";
import { LawPost } from "@/components/feed/LawPost";
import { SyncFooter } from "@/components/SyncFooter";
import { apiSafe } from "@/lib/api";
import { daysBetween, formatDayHeader, formatShort, isIsoDate, todayIso } from "@/lib/format";
import type { CalendarDay, DeptOut, LawDay, LawItem, Shortcut, SyncHealth } from "@/lib/types";

// 데이터가 하루 1~2회만 바뀌므로 캐시 적중률이 매우 높다.
export const revalidate = 3600;

/**
 * 홈 — 시행 피드.
 *
 * 하루치를 게시물로: 법률(중요한 순) → 정비성 개정 묶음 → 나머지 하위법령.
 * 같은 날 시행되는 하위법령은 모법 게시물의 답글로 접힌다.
 */
export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ date?: string; dept?: string }>;
}) {
  const params = await searchParams;
  const today = todayIso();
  const date = isIsoDate(params.date) ? params.date : today;
  const dept = params.dept;

  const query = new URLSearchParams({ date });
  if (dept) query.set("dept", dept);

  const [day, shortcuts, depts, health] = await Promise.all([
    apiSafe<LawDay | null>(`/api/laws/day?${query}`, null),
    apiSafe<Shortcut[]>(`/api/laws/shortcuts?date=${today}`, []),
    apiSafe<DeptOut[]>("/api/laws/departments", []),
    apiSafe<SyncHealth | null>("/api/health/sync", null, { revalidate: 300 }),
  ]);

  const total = day?.total ?? 0;
  const posts = day?.posts ?? [];
  const laws = posts.filter((p) => p.item.fact.law_type === "법률");
  const others = posts.filter((p) => p.item.fact.law_type !== "법률");
  const all: LawItem[] = [...(day?.main ?? []), ...(day?.folded ?? [])];

  const aside = (
    <>
      <AsideCard title="숫자로 보기">
        <Stats items={all} />
      </AsideCard>
      <AsideCard title="날짜">
        <ul className="-mx-2">
          {shortcuts.map((s) => (
            <li key={s.offset}>
              <Link
                href={s.offset === 0 ? "/" : `/?date=${s.date}`}
                className="flex min-h-[40px] items-center gap-2 rounded-lg px-2 text-body hover:bg-sunken"
              >
                <span className={s.date === date ? "font-bold" : ""}>
                  {s.offset === 0 ? "오늘" : s.offset === 3 ? "3일 후" : "일주일 후"}
                </span>
                <span className="tnum text-caption text-muted">{formatShort(s.date)}</span>
                <span className="tnum ml-auto text-caption text-muted">{s.count}건</span>
              </Link>
            </li>
          ))}
          <li>
            <Link
              href="/calendar"
              className="flex min-h-[40px] items-center gap-2 rounded-lg px-2 text-body text-point hover:bg-sunken"
            >
              <CalendarDays className="h-4 w-4" />
              캘린더로 보기
              <ChevronRight className="ml-auto h-4 w-4" />
            </Link>
          </li>
        </ul>
      </AsideCard>
      <AsideCard title="부처별">
        <Suspense fallback={null}>
          <DeptFilter depts={depts.slice(0, 15)} selected={dept} showTitle={false} />
        </Suspense>
      </AsideCard>
    </>
  );

  return (
    <Columns aside={aside}>
      <FeedHeader
        active="laws"
        title={`${formatDayHeader(date)}${date === today ? " · 오늘" : ""}`}
        subtitle={`${headline(today, date)} ${total}건`}
        prevHref={`/?date=${shift(date, -1)}`}
        nextHref={`/?date=${shift(date, 1)}`}
      />

      {total === 0 ? (
        <EmptyState />
      ) : (
        <>
          {laws.map((post) => (
            <LawPost key={post.item.fact.law_id} item={post.item}>
              {post.children}
            </LawPost>
          ))}
          {day?.bundles.map((bundle) => <BundlePost key={bundle.kind} bundle={bundle} />)}
          {others.map((post) => (
            <LawPost key={post.item.fact.law_id} item={post.item}>
              {post.children}
            </LawPost>
          ))}
        </>
      )}

      <div className="px-4">
        <SyncFooter health={health} />
      </div>
    </Columns>
  );
}

function Stats({ items }: { items: LawItem[] }) {
  const counts = new Map<string, number>();
  for (const item of items) {
    const key = item.fact.law_type ?? "기타";
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const rows = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5);
  if (rows.length === 0) return <p className="text-body text-muted">시행되는 법이 없습니다.</p>;
  const max = rows[0][1];
  return (
    <ul className="space-y-2">
      {rows.map(([kind, n]) => (
        <li key={kind} className="text-caption">
          <div className="flex justify-between">
            <span>{kind}</span>
            <span className="tnum font-semibold">{n}</span>
          </div>
          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-sunken">
            <div className="h-full rounded-full bg-point" style={{ width: `${(n / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function shift(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function headline(today: string, date: string): string {
  const diff = daysBetween(today, date);
  if (diff === 0) return "오늘부터 시행";
  return diff > 0 ? "시행 예정" : "시행";
}

/** 빈 상태는 다음 행동을 알려준다. */
async function EmptyState() {
  const next = await apiSafe<CalendarDay | null>("/api/calendar/next-effective", null);
  return (
    <div className="px-6 py-16 text-center">
      <p className="text-body-lg font-semibold">이 날 시행되는 법이 없습니다.</p>
      {next && (
        <Link
          href={`/?date=${next.date}`}
          className="mt-3 inline-flex items-center gap-1 rounded-full bg-text px-4 py-2 text-body font-semibold text-bg"
        >
          다음 시행일 {formatDayHeader(next.date)} · {next.count}건
          <ChevronRight className="h-4 w-4" />
        </Link>
      )}
    </div>
  );
}
