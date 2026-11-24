import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { Columns } from "@/components/feed/Columns";
import { DiffList } from "@/components/feed/DiffView";
import { PageHeader } from "@/components/feed/PageHeader";
import { Pager, pageCount, pageOf } from "@/components/feed/Pager";
import { PendingSwap } from "@/components/NavPending";
import { DiffBodySkeleton } from "@/components/feed/Skeletons";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { apiOrNull } from "@/lib/api";
import { formatFull, isIsoDate } from "@/lib/format";
import { lawPath } from "@/lib/share-paths";
import type { LawDetail } from "@/lib/types";

export const revalidate = 3600;

/** 한 쪽에 싣는 비교표 행 수. 행 하나가 카드보다 길어(조문 전/후) 목록보다 조금 크게 잡는다. */
const DIFF_PAGE = 50;

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ page?: string; on?: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const law = await apiOrNull<LawDetail>(`/api/items/law/${id}?diff_limit=1`);
  // 상세 화면과 같은 내용 — 색인은 상세 하나로
  return { title: law ? `${law.fact.official_name} 비교표` : "비교표", robots: { index: false } };
}

/** 전체 비교표 — 조문 수백 곳이 바뀌는 개정은 상세에 앞부분만 싣고 여기서 쪽을 나눠 본다. */
export default async function LawDiffPage({ params, searchParams }: Props) {
  const { id } = await params;
  const query = await searchParams;
  const page = pageOf(query.page);
  // ?on= — 상세에서 본 그 버전의 비교표 (없으면 현행)
  const on = query.on && isIsoDate(query.on) ? query.on : null;
  const offset = (page - 1) * DIFF_PAGE;
  const law = await apiOrNull<LawDetail>(
    `/api/items/law/${id}?diff_offset=${offset}&diff_limit=${DIFF_PAGE}${on ? `&on=${on}` : ""}`,
  );
  if (!law || law.diff_count === 0 || page > pageCount(law.diff_count, DIFF_PAGE)) notFound();
  const { fact } = law;

  return (
    <Columns>
      <PageHeader
        title="비교표 전체"
        subtitle={`${fact.official_name} · ${law.diff_count}곳`}
        backHref={lawPath(fact)}
      />
      <section className="flex flex-col gap-1 border-b border-border px-4 pb-4 pt-5">
        <h2 className="text-[20px] font-bold tracking-[-0.02em]">{law.ai?.easy_name ?? fact.official_name}</h2>
        <p className="text-[14px] text-muted">
          {formatFull(fact.effective_date)} 시행 · {offset + 1}–{offset + law.diff.length}번째 / {law.diff_count}곳
        </p>
      </section>
      <PendingSwap fallback={<DiffBodySkeleton />}>
        <div className="flex flex-col gap-3 px-4 py-4">
          <DiffList rows={law.diff} start={offset} />
          <p className="text-[12px] text-muted">법제처 신구법 비교를 바탕으로 자동 생성</p>
        </div>
        <Pager
          page={page}
          total={law.diff_count}
          size={DIFF_PAGE}
          href={(n) => {
            const q = new URLSearchParams({ ...(on ? { on } : {}), ...(n > 1 ? { page: String(n) } : {}) });
            return `/law/${fact.law_id}/diff${q.size ? `?${q}` : ""}`;
          }}
        />
      </PendingSwap>
      <SiteFooter source="law" />
    </Columns>
  );
}
