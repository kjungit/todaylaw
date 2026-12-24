import { Building2, CalendarDays, CalendarX2, Gavel, Megaphone, MessageSquareText } from "lucide-react";
import Link from "next/link";
import { redirect } from "next/navigation";

import { KeywordPromo, MiniCalendar, UpcomingList } from "@/components/aside/Widgets";
import { Columns } from "@/components/feed/Columns";
import { HomeHeader } from "@/components/feed/PageHeader";
import { FeedViewSwitch, FeedViewToggle } from "@/components/feed/FeedView";
import { BillPost, BundlePost, LawPost } from "@/components/feed/Post";
import { AccentRow, StickyBar, UpcomingRow } from "@/components/feed/Rows";
import { BillCard, LawCard } from "@/components/feed/SummaryCard";
import { SiteFooter, StaleBanner } from "@/components/feed/SiteFooter";
import { TabBar } from "@/components/feed/TabBar";
import { JsonLd } from "@/components/JsonLd";
import { PendingSwap } from "@/components/NavPending";
import { FeedSkeleton } from "@/components/feed/Skeletons";
import { PopularTicker, type TickerItem } from "@/components/PopularTicker";
import { apiSafe } from "@/lib/api";
import { formatDayHeader, formatMonthDay, isIsoDate, todayIso } from "@/lib/format";
import { SITE_DESCRIPTION, pageMeta, siteGraph } from "@/lib/seo";
import { billWindow } from "@/lib/periods";
import type { BillCounts, BillItem, CalendarDay, DateGroup, LawDay, PopularOut, Shortcut } from "@/lib/types";

// 데이터가 하루 1~2회만 바뀌므로 캐시 적중률이 매우 높다.
export const revalidate = 3600;
export const metadata = pageMeta({
  title: { absolute: "오늘의 법 — 오늘부터 시행되는 법을 쉬운 말로" },
  description: SITE_DESCRIPTION,
  path: "/",
});

/** 지금 많이 보는 법 — 최근 7일 조회수 상위(법령·의안 각 5개)를 번갈아 굴린다. */
async function PopularSection() {
  const popular = await apiSafe<PopularOut>("/api/popular", { laws: [], bills: [] }, { revalidate: 600 });
  const items: TickerItem[] = [];
  for (let i = 0; i < Math.max(popular.laws.length, popular.bills.length); i++) {
    const law = popular.laws[i];
    if (law) items.push({ type: "law", id: law.id, title: law.title });
    const bill = popular.bills[i];
    if (bill) items.push({ type: "bill", id: bill.id, title: bill.title });
  }
  if (items.length === 0) return null;
  return <PopularTicker items={items} />;
}

/** 홈 피드는 요약본 — 법률 전부 + 나머지 앞쪽 일부. 전체는 날짜별 화면에서. */
const HOME_POSTS = 20;
const HOME_BILLS = 10;

const TABS = [
  { key: "law", label: "시행", href: "/" },
  { key: "bill", label: "발의", href: "/?tab=bill" },
];

/** 홈 (HomeFeed / DeskHome) — 오늘 시행 · 오늘 발의 두 탭. */
export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ tab?: string; date?: string }>;
}) {
  const params = await searchParams;
  // 예전 주소(/?date=…)는 날짜별 화면으로
  if (isIsoDate(params.date)) redirect(`/date/${params.date}`);
  const tab = params.tab === "bill" ? "bill" : "law";
  const today = todayIso();

  const aside = (
    <>
      <MiniCalendar />
      <UpcomingList />
      <KeywordPromo />
    </>
  );

  return (
    <Columns aside={aside} feed>
      <JsonLd data={siteGraph()} />
      <HomeHeader>
        <TabBar tabs={TABS} active={tab} />
      </HomeHeader>
      <StaleBanner />
      <PopularSection />
      {/* 누른 탭의 색으로 — 지금이 시행이면 다음은 발의 */}
      <PendingSwap top={100} fallback={<FeedSkeleton tone={tab === "law" ? "bill" : "law"} />}>
        {tab === "law" ? <LawTab today={today} /> : <BillTab today={today} />}
      </PendingSwap>
      <SiteFooter variant="full" />
    </Columns>
  );
}

async function LawTab({ today }: { today: string }) {
  const [day, shortcuts] = await Promise.all([
    apiSafe<LawDay | null>(`/api/laws/day?date=${today}`, null),
    apiSafe<Shortcut[]>(`/api/laws/shortcuts?date=${today}`, []),
  ]);
  const total = day?.total ?? 0;
  const posts = day?.posts ?? [];
  const laws = posts.filter((p) => p.item.fact.law_type === "법률");
  const others = posts.filter((p) => p.item.fact.law_type !== "법률");
  const shown = [...laws, ...others.slice(0, Math.max(0, HOME_POSTS - laws.length))];
  const hidden = total - shown.reduce((n, p) => n + 1 + p.children.length, 0);

  return (
    <>
      <StickyBar
        top={100}
        left={<span className="text-[17px] font-bold">{formatDayHeader(today)}</span>}
        right={
          <>
            오늘부터 시행 <b className="tnum font-bold text-point">{total}건</b>
          </>
        }
        tools={total > 0 && <FeedViewToggle />}
      />
      {total === 0 ? (
        <EmptyToday />
      ) : (
        <>
          <FeedViewSwitch
            note="AI 요약은 참고용이며 법적 효력이 없습니다 · 출처 국가법령정보센터"
            card={shown.map((post) => (
              <LawCard key={post.item.fact.law_id} item={post.item} children={post.children} today={today} />
            ))}
            list={shown.map((post) => (
              <LawPost key={post.item.fact.law_id} item={post.item} children={post.children} today={today} linkDept />
            ))}
          />
          {hidden > 0 && (
            <AccentRow href={`/date/${today}`} indent>
              {laws.length === shown.length ? "하위 법령" : "나머지 법령"} {hidden}건 더 보기
            </AccentRow>
          )}
          {shown.length === posts.length && (day?.bundles ?? []).map((b) => <BundlePost key={b.kind} bundle={b} />)}
        </>
      )}
      {shortcuts
        .filter((s) => s.offset > 0)
        .map((s) => (
          <UpcomingRow
            key={s.offset}
            href={`/date/${s.date}`}
            title={formatDayHeader(s.date)}
            sub={s.offset === 3 ? "3일 후 시행" : "일주일 후 시행"}
            count={s.count}
          />
        ))}
      <NavRows />
    </>
  );
}

async function BillTab({ today }: { today: string }) {
  // 국회 오픈 API 는 그날 발의분을 다음 날 내려준다 → '오늘' 대신 가장 최근 발의일을 보여준다.
  const [latest, counts] = await Promise.all([
    // 앞의 HOME_BILLS 건만 받는다. count 는 그날 전체 건수
    apiSafe<DateGroup | null>(`/api/bills/latest?limit=${HOME_BILLS}`, null),
    apiSafe<BillCounts>(`/api/bills/counts`, { today: 0, week: 0, month: 0, latest_count: 0 }),
  ]);
  const items = (latest?.items ?? []) as BillItem[];
  const total = latest?.count ?? 0;
  const isToday = latest?.date === today;

  return (
    <>
      <StickyBar
        top={100}
        left={<span className="text-[17px] font-bold">{formatDayHeader(latest?.date ?? today)}</span>}
        right={
          <>
            {isToday ? "오늘 발의" : "최근 발의"} <b className="tnum font-bold text-point">{total}건</b>
          </>
        }
        tools={items.length > 0 && <FeedViewToggle />}
      />
      {latest && !isToday && (
        <p className="border-b border-border bg-sunken px-4 py-2 text-[12px] text-muted">
          국회 공개 데이터는 하루쯤 늦게 올라와요. 오늘 발의된 법안은 내일 보여드려요.
        </p>
      )}
      {items.length === 0 ? (
        <p className="border-b border-border px-6 py-12 text-center text-[15px] text-muted">
          발의된 법안 정보가 아직 없어요.
        </p>
      ) : (
        <FeedViewSwitch
          note="AI 요약은 참고용이며 법적 효력이 없습니다 · 출처 열린국회정보"
          card={items.map((item) => (
            <BillCard key={item.fact.bill_id} item={item} />
          ))}
          list={items.map((item) => (
            <BillPost key={item.fact.bill_id} item={item} />
          ))}
        />
      )}
      {total > items.length && (
        <AccentRow href="/bills" indent>
          발의 법안 {total - items.length}건 더 보기
        </AccentRow>
      )}
      {(["week", "month"] as const).map((period) => {
        // 주 · 달은 최근 발의일 기준(API 와 같은 규칙) — 월요일 · 1일에도 비지 않는다
        const w = billWindow(period, counts.latest_date ?? today, today);
        return (
          <UpcomingRow
            key={period}
            href={`/bills?period=${period}`}
            title={w.title}
            sub={`${w.range} 발의`}
            count={period === "week" ? counts.week : counts.month}
          />
        );
      })}
      <NavRows />
    </>
  );
}

function NavRows() {
  return (
    <>
      <AccentRow href="/calendar" icon={<CalendarDays className="h-[18px] w-[18px]" strokeWidth={1.8} />}>
        캘린더로 보기
      </AccentRow>
      <AccentRow href="/dept" icon={<Building2 className="h-[18px] w-[18px]" strokeWidth={1.8} />}>
        부처별로 보기
      </AccentRow>
      <AccentRow href="/bills?period=notice" icon={<MessageSquareText className="h-[18px] w-[18px]" strokeWidth={1.8} />}>
        의견 받는 중인 입법예고 보기
      </AccentRow>
      <AccentRow href="/bills?period=passed" icon={<Gavel className="h-[18px] w-[18px]" strokeWidth={1.8} />}>
        본회의 통과 법안 · 표결 보기
      </AccentRow>
      <AccentRow href="/petitions" icon={<Megaphone className="h-[18px] w-[18px]" strokeWidth={1.8} />}>
        국회 청원 보기
      </AccentRow>
    </>
  );
}

/** 오늘 0건 (StateEmpty 보드) — 다음 행동을 알려준다. */
async function EmptyToday() {
  const [next, counts] = await Promise.all([
    apiSafe<CalendarDay | null>("/api/calendar/next-effective", null),
    apiSafe<BillCounts | null>(`/api/bills/counts`, null),
  ]);
  const billCount = counts?.latest_count ?? 0;
  return (
    <>
      <section className="flex flex-col items-center gap-2 border-b border-border px-6 pb-9 pt-10 text-center">
        <span className="flex h-14 w-14 items-center justify-center rounded-full bg-sunken text-muted">
          <CalendarX2 className="h-[26px] w-[26px]" strokeWidth={1.8} />
        </span>
        <h2 className="mt-2 text-[18px] font-bold">오늘 시행되는 법은 없습니다</h2>
        {next && (
          <>
            <p className="text-[14px] text-muted">
              다음 시행일은 {formatDayHeader(next.date)}, {next.count}건이에요
            </p>
            <Link
              href={`/date/${next.date}`}
              className="mt-3 inline-flex h-11 items-center rounded-full bg-text px-5 text-[14px] font-bold text-bg"
            >
              {formatMonthDay(next.date)} 법 미리 보기 →
            </Link>
          </>
        )}
      </section>
      {billCount > 0 && (
        <Link
          href="/bills"
          className="flex min-h-[52px] items-center justify-between border-b border-border px-4 text-[14px] hover:bg-sunken/60"
        >
          <span className="font-semibold">
            {counts?.latest_date ? `최근 발의된 법안 · ${formatMonthDay(counts.latest_date)}` : "최근 발의된 법안"}
          </span>
          <b className="tnum font-bold">{billCount}건 →</b>
        </Link>
      )}
    </>
  );
}
