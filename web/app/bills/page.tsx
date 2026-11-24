import type { Metadata } from "next";

import { BillSteps, KeywordPromo } from "@/components/aside/Widgets";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { PAGE_SIZE, Pager, pageOf } from "@/components/feed/Pager";
import { FeedViewSwitch, FeedViewToggle } from "@/components/feed/FeedView";
import { BillPost } from "@/components/feed/Post";
import { StickyBar } from "@/components/feed/Rows";
import { BillCard } from "@/components/feed/SummaryCard";
import { PendingSwap } from "@/components/NavPending";
import { FeedSkeleton } from "@/components/feed/Skeletons";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { TabBar } from "@/components/feed/TabBar";
import { apiSafe } from "@/lib/api";
import { formatDayHeader, formatMonthDay, todayIso } from "@/lib/format";
import { BILL_PERIODS, periodLabel, type BillPeriod } from "@/lib/periods";
import { pageMeta } from "@/lib/seo";
import type { BillCounts, BillItem, DateGroup } from "@/lib/types";

export const revalidate = 3600;

/** 기간 · 쪽마다 내용이 달라 주소를 그대로 대표 주소로 쓴다. */
function billsHref(period: BillPeriod, n: number): string {
  const q = new URLSearchParams();
  if (period !== "today") q.set("period", period);
  if (n > 1) q.set("page", String(n));
  const s = q.toString();
  return s ? `/bills?${s}` : "/bills";
}

const periodOf = (raw?: string): BillPeriod =>
  BILL_PERIODS.some((p) => p.value === raw) ? (raw as BillPeriod) : "today";

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }): Promise<Metadata> {
  const params = await searchParams;
  const period = periodOf(params.period);
  const page = pageOf(params.page);
  const label = { today: "최근", week: "이번 주", month: "이번 달" }[period];
  return pageMeta({
    title: `${label} 발의 법안${page > 1 ? ` ${page}쪽` : ""}`,
    description: `${label} 국회에 발의된 법안을 쉬운 제목과 한 줄 요약으로 정리했습니다. 대표발의 의원과 처리 상태, 열린국회정보 원문을 확인하세요.`,
    path: billsHref(period, page),
  });
}

type SearchParams = Promise<{ period?: string; page?: string }>;

// 첫 탭은 '오늘'이 아니라 최근 발의일 — 국회 오픈 API 가 당일분을 다음 날 내려주기 때문이다.
const TAB_LABEL: Record<BillPeriod, string> = { today: "최근", week: "이번주", month: "이번달" };

/** 발의 법안 (BillsFeed / DeskBills) — 오늘 · 이번주 · 이번달. */
export default async function BillsPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  const params = await searchParams;
  const page = pageOf(params.page);
  const slice = `offset=${(page - 1) * PAGE_SIZE}&limit=${PAGE_SIZE}`;
  const period = periodOf(params.period);
  const today = todayIso();

  // PAGE_SIZE 건씩 받는다 — 한 달이면 700건이 넘는다. 전체 건수는 따로(counts) 받는다.
  const [groups, counts] = await Promise.all([
    period === "today"
      ? apiSafe<DateGroup | null>(`/api/bills/latest?${slice}`, null).then((g) => (g ? [g] : []))
      : apiSafe<DateGroup[]>(`/api/bills/grouped?period=${period}&${slice}`, []),
    period === "today" ? null : apiSafe<BillCounts | null>(`/api/bills/counts`, null),
  ]);
  const total =
    period === "today"
      ? (groups[0]?.count ?? 0)
      : period === "week"
        ? (counts?.week ?? 0)
        : (counts?.month ?? 0);
  const pageHref = (n: number) => billsHref(period, n);
  const subtitle =
    period === "today" ? (groups[0] ? `${formatMonthDay(groups[0].date)} 발의` : "최근 발의") : periodLabel(period, today);

  return (
    <Columns
      feed
      aside={
        <>
          <BillSteps />
          <KeywordPromo />
        </>
      }
    >
      <PageHeader title="발의 법안" subtitle={`${subtitle} · ${total}건`} backHref="/">
        <TabBar
          barWidth={44}
          active={period}
          tabs={BILL_PERIODS.map((p) => ({
            key: p.value,
            label: TAB_LABEL[p.value],
            href: p.value === "today" ? "/bills" : `/bills?period=${p.value}`,
          }))}
        />
      </PageHeader>

      <PendingSwap top={100} fallback={<FeedSkeleton tone="bill" />}>
        {groups.length === 0 ? (
          <p className="px-6 py-16 text-center text-[15px] text-muted">해당 기간에 발의된 법안이 없어요.</p>
        ) : (
          groups.map((group, i) => (
            <section key={group.date}>
              <StickyBar
                top={100}
                left={<span className="text-[15px] font-bold">{formatDayHeader(group.date)}</span>}
                right={<span className="tnum">{group.count}건</span>}
                tools={i === 0 && <FeedViewToggle />}
              />
              <FeedViewSwitch
                note={i === groups.length - 1 ? "AI 요약은 참고용이며 법적 효력이 없습니다 · 출처 열린국회정보" : undefined}
                card={(group.items as BillItem[]).map((item) => (
                  <BillCard key={item.fact.bill_id} item={item} />
                ))}
                list={(group.items as BillItem[]).map((item) => (
                  <BillPost key={item.fact.bill_id} item={item} />
                ))}
              />
            </section>
          ))
        )}
        <Pager page={page} total={total} href={pageHref} />
      </PendingSwap>
      <SiteFooter source="bill" />
    </Columns>
  );
}
