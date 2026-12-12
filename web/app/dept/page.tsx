import { ChevronRight } from "lucide-react";
import Link from "next/link";

import { UpcomingList } from "@/components/aside/Widgets";
import { InitialAvatar } from "@/components/feed/Avatar";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { JsonLd } from "@/components/JsonLd";
import { TONE } from "@/components/ToneCard";
import { apiSafe } from "@/lib/api";
import { initials } from "@/lib/avatar";
import { collectionPage, pageMeta } from "@/lib/seo";
import type { DeptSummary } from "@/lib/types";

export const revalidate = 3600;
const DESCRIPTION =
  "정부 부처별로 이번 달 시행되는 법령과 시행 예정 법령을 모았습니다. 관심 있는 부처를 골라 바뀌는 법을 확인하세요.";

export const metadata = pageMeta({ title: "부처별 시행 법령", description: DESCRIPTION, path: "/dept" });

/** 부처 목록 (DeptIndex / DeskDeptIndex) — 이번 달 시행 많은 순. */
export default async function DeptIndexPage() {
  const rows = await apiSafe<DeptSummary[]>("/api/laws/departments/summary", []);

  return (
    <Columns aside={<UpcomingList />}>
      <PageHeader title="부처별" subtitle="이번 달 시행 많은 순" backHref="/" />
      {rows.length > 0 && (
        <JsonLd
          data={collectionPage({
            name: "부처별 시행 법령",
            path: "/dept",
            description: DESCRIPTION,
            items: rows.map((d) => ({ name: d.dept_name, path: `/dept/${d.dept_code}` })),
          })}
        />
      )}
      {rows.length === 0 && <p className="px-6 py-16 text-center text-[15px] text-muted">부처 정보가 아직 없어요.</p>}
      {rows.map((d) => {
        const latest = d.next ?? d.recent;
        return (
          <Link
            key={d.dept_code}
            href={`/dept/${d.dept_code}`}
            className="flex min-h-[72px] items-center gap-3 border-b border-border px-4 py-2 transition-colors hover:bg-point/[0.04]"
          >
            <InitialAvatar text={initials(d.dept_name)} size={44} className={TONE.law.dot} />
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="text-[17px] font-bold tracking-[-0.02em]">{d.dept_name}</span>
              {latest && (
                <span className="truncate text-[13px] text-muted">
                  <b className="font-bold text-point">{latest === d.next ? "예정" : "최근"}</b> · {latest.title}
                </span>
              )}
            </span>
            <span className="tnum flex shrink-0 items-center gap-1 text-[14px] font-bold text-point">
              {d.month_count}건
              <ChevronRight className="h-4 w-4 text-muted" strokeWidth={2} />
            </span>
          </Link>
        );
      })}
      <SiteFooter source="law" />
    </Columns>
  );
}
