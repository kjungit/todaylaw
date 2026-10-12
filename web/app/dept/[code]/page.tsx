import { notFound } from "next/navigation";

import { OtherDepts } from "@/components/aside/Widgets";
import { InitialAvatar } from "@/components/feed/Avatar";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { PAGE_SIZE, Pager, pageOf } from "@/components/feed/Pager";
import { LawPost } from "@/components/feed/Post";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { TabBar } from "@/components/feed/TabBar";
import { apiSafe } from "@/lib/api";
import { initials } from "@/lib/avatar";
import { addDays, todayIso } from "@/lib/format";
import type { DeptSummary, LawItem } from "@/lib/types";

export const revalidate = 3600;

/** 탭이 보는 범위 — API 가 한 번에 92일까지 허용한다. */
const WINDOW = 90;

async function getDept(code: string): Promise<DeptSummary | null> {
  const rows = await apiSafe<DeptSummary[]>("/api/laws/departments/summary", []);
  return rows.find((r) => r.dept_code === code) ?? null;
}

export async function generateMetadata({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const dept = await getDept(code);
  return { title: dept?.dept_name ?? "부처" };
}

/** 부처별 (DeptFeed / DeskDept) — 프로필 + 시행 예정 / 최근 시행 탭. */
export default async function DeptPage({
  params,
  searchParams,
}: {
  params: Promise<{ code: string }>;
  searchParams: Promise<{ tab?: string; page?: string }>;
}) {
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

  return (
    <Columns aside={<OtherDepts exclude={code} />}>
      <PageHeader
        title={dept.dept_name}
        subtitle={`이번 달 ${dept.month_count}건 · 예정 ${dept.upcoming_count}건`}
        backHref="/dept"
      />

      <section className="flex flex-col gap-3.5 px-4 pt-5">
        <InitialAvatar text={initials(dept.dept_name)} size={64} />
        <h2 className="text-[22px] font-bold tracking-[-0.02em]">{dept.dept_name}</h2>
        <div className="flex gap-[18px] text-[14px] text-muted">
          <span>
            <b className="tnum font-bold text-text">{dept.month_count}</b> 이번 달 시행
          </span>
          <span>
            <b className="tnum font-bold text-text">{dept.upcoming_count}</b> 시행 예정
          </span>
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

      {items.length === 0 ? (
        <p className="px-6 py-16 text-center text-[15px] text-muted">
          {tab === "upcoming" ? "앞으로 3달 안에 시행될 법령이 없어요." : "최근 3달 동안 시행된 법령이 없어요."}
        </p>
      ) : (
        items
          .slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)
          .map((item) => <LawPost key={`${item.fact.law_id}-${item.fact.effective_date}`} item={item} today={today} />)
      )}
      <Pager
        page={page}
        total={items.length}
        href={(n) => `/dept/${code}?${new URLSearchParams({ ...(tab === "upcoming" ? { tab } : {}), ...(n > 1 ? { page: String(n) } : {}) })}`}
      />
      <SiteFooter source="law" />
    </Columns>
  );
}
