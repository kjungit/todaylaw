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
import { formatDayHeader, formatMonthDay, noticeLeft, todayIso } from "@/lib/format";
import { BILL_PERIODS, billWindow, type BillPeriod } from "@/lib/periods";
import { pageMeta } from "@/lib/seo";
import type { BillCounts, BillItem, DateGroup, NoticesOut, PassedOut } from "@/lib/types";

export const revalidate = 3600;

/** 발의 기간 탭 + 입법예고(의견 접수 중) · 본회의 통과 탭. */
type BillTab = BillPeriod | "notice" | "passed";

/** 기간 · 쪽마다 내용이 달라 주소를 그대로 대표 주소로 쓴다. */
function billsHref(period: BillTab, n: number): string {
  const q = new URLSearchParams();
  if (period !== "today") q.set("period", period);
  if (n > 1) q.set("page", String(n));
  const s = q.toString();
  return s ? `/bills?${s}` : "/bills";
}

const periodOf = (raw?: string): BillTab =>
  raw === "passed" || raw === "notice" || BILL_PERIODS.some((p) => p.value === raw) ? (raw as BillTab) : "today";

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }): Promise<Metadata> {
  const params = await searchParams;
  const period = periodOf(params.period);
  const page = pageOf(params.page);
  if (period === "passed") {
    return pageMeta({
      title: `본회의 통과 법안${page > 1 ? ` ${page}쪽` : ""}`,
      description:
        "국회 본회의를 통과한 법안을 처리일 순으로 정리했습니다. 찬성 · 반대 · 기권 · 불참 표결 결과와 정당별 · 의원별 표결을 국회 공개 기록 그대로 확인하세요.",
      path: billsHref(period, page),
    });
  }
  if (period === "notice") {
    return pageMeta({
      title: `의견 받는 중인 입법예고${page > 1 ? ` ${page}쪽` : ""}`,
      description:
        "국회가 지금 국민 의견을 받고 있는 법안을 마감이 가까운 순으로 정리했습니다. 쉬운 요약을 읽고 국회 입법예고 사이트에서 바로 의견을 낼 수 있습니다.",
      path: billsHref(period, page),
    });
  }
  const label = { today: "최근", week: "이번 주", month: "이번 달" }[period];
  return pageMeta({
    title: `${label} 발의 법안${page > 1 ? ` ${page}쪽` : ""}`,
    description: `${label} 국회에 발의된 법안을 쉬운 제목과 한 줄 요약으로 정리했습니다. 대표발의 의원과 처리 상태, 열린국회정보 원문을 확인하세요.`,
    path: billsHref(period, page),
  });
}

type SearchParams = Promise<{ period?: string; page?: string }>;


/** 발의 법안 (BillsFeed / DeskBills) — 오늘 · 이번주 · 이번달 · 입법예고 · 통과. */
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
  // 입법예고 · 통과는 발의일이 아니라 마감일 · 처리일로 묶여 온다.
  const listed = period === "passed" ? "passed" : period === "notice" ? "notices" : null;
  const [groups, counts, list] = await Promise.all([
    listed
      ? Promise.resolve([] as DateGroup[])
      : period === "today"
        ? apiSafe<DateGroup | null>(`/api/bills/latest?${slice}`, null).then((g) => (g ? [g] : []))
        : apiSafe<DateGroup[]>(`/api/bills/grouped?period=${period}&${slice}`, []),
    apiSafe<BillCounts | null>(`/api/bills/counts`, null),
    listed
      ? apiSafe<PassedOut | NoticesOut | null>(`/api/bills/${listed}?${slice}`, null)
      : Promise.resolve(null),
  ]);
  if (list) groups.push(...list.groups);
  const total =
    listed
      ? (list?.total ?? 0)
      : period === "today"
        ? (groups[0]?.count ?? 0)
        : period === "week"
          ? (counts?.week ?? 0)
          : (counts?.month ?? 0);
  const pageHref = (n: number) => billsHref(period, n);
  // 주 · 달은 최근 발의일 기준(API 와 같은 규칙) — 월요일엔 '지난주', 1일엔 '지난달'
  const anchor = counts?.latest_date ?? today;
  const subtitle =
    period === "passed"
      ? "본회의 통과"
      : period === "notice"
      ? "의견 받는 중"
      : period === "today"
      ? groups[0]
        ? `${formatMonthDay(groups[0].date)} 발의`
        : "최근 발의"
        : billWindow(period, anchor, today).range;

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
          tabs={[
            ...BILL_PERIODS.map((p) => ({
              key: p.value,
              label: billWindow(p.value, anchor, today).title,
              href: p.value === "today" ? "/bills" : `/bills?period=${p.value}`,
            })),
            { key: "notice", label: "입법예고", href: "/bills?period=notice" },
            { key: "passed", label: "통과", href: "/bills?period=passed" },
          ]}
        />
      </PageHeader>

      <PendingSwap top={100} fallback={<FeedSkeleton tone="bill" />}>
        {period === "notice" && groups.length > 0 && (
          <p className="px-4 pb-1 pt-4 text-[14px] leading-relaxed text-muted">
            국회가 법안을 심사하기 전에 국민 의견을 받는 기간이에요. 법안을 누르면 의견을 내는 곳으로 갈 수 있어요.
          </p>
        )}
        {groups.length === 0 ? (
          <p className="px-6 py-16 text-center text-[15px] text-muted">
            {period === "passed"
              ? "아직 통과 법안을 불러오지 못했어요."
              : period === "notice"
                ? "지금 의견을 받는 입법예고가 없어요."
                : "해당 기간에 발의된 법안이 없어요."}
          </p>
        ) : (
          groups.map((group, i) => (
            <section key={group.date}>
              <StickyBar
                top={100}
                left={
                  <span className="text-[15px] font-bold">
                    {formatDayHeader(group.date)}
                    {period === "passed" && " 본회의"}
                    {period === "notice" && ` · ${noticeLeft(group.date) ?? "마감"}`}
                  </span>
                }
                right={<span className="tnum">{group.count}건</span>}
                tools={i === 0 && <FeedViewToggle />}
              />
              <FeedViewSwitch
                note={i === groups.length - 1 ? "AI 요약은 참고용이며 법적 효력이 없습니다 · 출처 열린국회정보" : undefined}
                card={(group.items as BillItem[]).map((item) => (
                  <BillCard key={item.fact.bill_id} item={item} showNotice={period !== "notice"} />
                ))}
                list={(group.items as BillItem[]).map((item) => (
                  <BillPost key={item.fact.bill_id} item={item} showNotice={period !== "notice"} />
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
