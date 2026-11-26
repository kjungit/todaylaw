import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { OtherDepts } from "@/components/aside/Widgets";
import { InitialAvatar } from "@/components/feed/Avatar";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { PAGE_SIZE, Pager, pageOf } from "@/components/feed/Pager";
import { FeedViewSwitch, FeedViewToggle } from "@/components/feed/FeedView";
import { LawPost } from "@/components/feed/Post";
import { StickyBar } from "@/components/feed/Rows";
import { LawCard } from "@/components/feed/SummaryCard";
import { JsonLd } from "@/components/JsonLd";
import { PendingSwap } from "@/components/NavPending";
import { FeedSkeleton } from "@/components/feed/Skeletons";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { TabBar } from "@/components/feed/TabBar";
import { TONE } from "@/components/ToneCard";
import { apiSafe } from "@/lib/api";
import { initials } from "@/lib/avatar";
import { addDays, todayIso } from "@/lib/format";
import { breadcrumb, pageMeta } from "@/lib/seo";
import type { DeptSummary, LawItem } from "@/lib/types";
import { cn } from "@/lib/utils";

export const revalidate = 3600;

/** 탭이 보는 범위 — API 가 한 번에 92일까지 허용한다. */
const WINDOW = 90;

async function getDept(code: string): Promise<DeptSummary | null> {
  const rows = await apiSafe<DeptSummary[]>("/api/laws/departments/summary", []);
  return rows.find((r) => r.dept_code === code) ?? null;
}

type Props = { params: Promise<{ code: string }>; searchParams: Promise<{ tab?: string; page?: string }> };

function deptHref(code: string, tab: string, n = 1): string {
  const q = new URLSearchParams({ ...(tab === "upcoming" ? { tab } : {}), ...(n > 1 ? { page: String(n) } : {}) });
  return `/dept/${code}${q.size ? `?${q}` : ""}`;
}

export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  const { code } = await params;
  const query = await searchParams;
  const dept = await getDept(code);
  if (!dept) return { title: "부처" };
  const upcoming = query.tab === "upcoming";
  return pageMeta({
    title: `${dept.dept_name} ${upcoming ? "시행 예정" : "최근 시행"} 법령`,
    description: `${dept.dept_name} 소관 법령 — 이번 달 시행 ${dept.month_count}건, 시행 예정 ${dept.upcoming_count}건. 바뀌는 내용을 쉬운 말로 확인하세요.`,
    path: deptHref(code, upcoming ? "upcoming" : "recent", pageOf(query.page)),
  });
}

const itemKey = (item: LawItem) => `${item.fact.law_id}-${item.fact.effective_date}`;

/** 부처별 (DeptFeed / DeskDept) — 프로필 + 시행 예정 / 최근 시행 탭. */
export default async function DeptPage({ params, searchParams }: Props) {
  const { code } = await params;
  if (!/^\d{1,10}$/.test(code)) notFound();
  const query = await searchParams;
  const tab = query.tab === "upcoming" ? "upcoming" : "recent";
  const page = pageOf(query.page);
  const today = todayIso();
  const dept = await getDept(code);
  if (!dept) notFound();

  const [from, to] = tab === "upcoming" ? [addDays(today, 1), addDays(today, WINDOW)] : [addDays(today, -WINDOW), today];
  const items = await apiSafe<LawItem[]>(`/api/laws/effective?from=${from}&to=${to}&dept=${code}`, []);
  // 예정은 가까운 순, 최근은 최신 순
  if (tab === "recent") items.reverse();
  const shown = items.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return (
    <Columns feed aside={<OtherDepts exclude={code} />}>
      <JsonLd
        data={breadcrumb([
          { name: "오늘의 법", path: "/" },
          { name: "부처별", path: "/dept" },
          { name: dept.dept_name, path: `/dept/${code}` },
        ])}
      />
      <PageHeader
        title={dept.dept_name}
        titleAs="p"
        subtitle={`이번 달 ${dept.month_count}건 · 예정 ${dept.upcoming_count}건`}
        backHref="/dept"
      />

      {/* 상세 상단과 같은 색 면 카드(시행 = 파랑) */}
      <section className="px-4 pt-4">
        <div className={cn("flex items-center gap-4 rounded-[24px] border px-5 py-5", TONE.law.surface)}>
          <InitialAvatar text={initials(dept.dept_name)} size={64} className={TONE.law.dot} />
          <div className="flex min-w-0 flex-col gap-1.5">
            <h1 className="text-[24px] font-extrabold leading-[1.25] tracking-[-0.035em]">{dept.dept_name}</h1>
            <div className="flex flex-wrap gap-x-[18px] text-[14px] text-muted">
              <span>
                이번 달 시행 <b className="tnum font-bold text-point">{dept.month_count}건</b>
              </span>
              <span>
                시행 예정 <b className="tnum font-bold text-point">{dept.upcoming_count}건</b>
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="sticky top-[52px] z-10 mt-2.5 border-b border-border bg-bg/90 backdrop-blur">
        <TabBar
          barWidth={56}
          active={tab}
          tabs={[
            { key: "upcoming", label: "시행 예정", href: `/dept/${code}?tab=upcoming` },
            { key: "recent", label: "최근 시행", href: `/dept/${code}` },
          ]}
        />
      </div>

      <PendingSwap top={100} fallback={<FeedSkeleton tone="law" />}>
        {items.length === 0 ? (
          <p className="px-6 py-16 text-center text-[15px] text-muted">
            {tab === "upcoming" ? "앞으로 3달 안에 시행될 법령이 없어요." : "최근 3달 동안 시행된 법령이 없어요."}
          </p>
        ) : (
          <>
            <StickyBar
              top={100}
              left={<span className="text-[15px] font-bold">{tab === "upcoming" ? "앞으로 3달" : "최근 3달"}</span>}
              right={<span className="tnum">{items.length}건</span>}
              tools={<FeedViewToggle />}
            />
            <FeedViewSwitch
              note="AI 요약은 참고용이며 법적 효력이 없습니다 · 출처 국가법령정보센터"
              card={shown.map((item) => (
                <LawCard key={itemKey(item)} item={item} today={today} showWhen />
              ))}
              list={shown.map((item) => (
                <LawPost key={itemKey(item)} item={item} today={today} />
              ))}
            />
          </>
        )}
        <Pager
          page={page}
          total={items.length}
          href={(n) => deptHref(code, tab, n)}
        />
      </PendingSwap>
      <SiteFooter source="law" />
    </Columns>
  );
}
