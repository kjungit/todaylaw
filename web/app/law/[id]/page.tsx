import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AIBlock } from "@/components/AIDisclaimer";
import { DiffTable, DiffUnavailable } from "@/components/DiffTable";
import { ReactionButtons } from "@/components/ReactionButtons";
import { ShareSheet } from "@/components/ShareSheet";
import { StatusBadge } from "@/components/StatusBadge";
import { apiSafe } from "@/lib/api";
import { formatDot, formatFull, lawStatusView } from "@/lib/format";
import type { LawDetail } from "@/lib/types";

export const revalidate = 3600;

async function getLaw(id: string): Promise<LawDetail | null> {
  return apiSafe<LawDetail | null>(`/api/items/law/${id}`, null);
}

/**
 * OG 태그를 SSR 로 주입한다. 이게 없으면 어디에 공유해도 링크가 밋밋하게 나간다.
 * og:title 에는 AI 가 만든 쉬운 이름을, 정식 법령명은 description 에 붙인다.
 */
export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const law = await getLaw(id);
  if (!law) return { title: "찾을 수 없음" };

  const title = law.ai?.easy_name ?? law.fact.official_name;
  const description = law.ai?.one_liner
    ? `${law.ai.one_liner} · ${law.fact.official_name}`
    : `${law.fact.official_name} (${law.fact.revision_type ?? "개정"}) · ${formatFull(law.fact.effective_date)} 시행`;

  return {
    title,
    description,
    openGraph: { title, description, type: "article" },
    twitter: { card: "summary_large_image", title, description },
  };
}

export default async function LawPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const law = await getLaw(id);
  if (!law) notFound();

  const status = lawStatusView(law.fact.effective_date, law.fact.revision_type);
  const hasDiff = law.diff.length > 0;

  return (
    <article className="mx-auto max-w-2xl">
      <StatusBadge status={status} />

      {/* 큰 제목은 AI 가 만든 쉬운 이름. AI 요약이 없으면 정식명칭이 그대로 제목이 된다. */}
      <h1 className="mt-3 text-display sm:text-display-lg">
        {law.ai?.easy_name ?? law.fact.official_name}
      </h1>
      {law.ai && <p className="mt-2 text-body-lg text-muted">{law.ai.one_liner}</p>}

      {/* 사실 데이터 — AI 가 건드리지 않는 값들 */}
      <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-caption">
        <Row label="정식명칭" value={law.fact.official_name} />
        <Row label="구분" value={[law.fact.revision_type, law.fact.law_type].filter(Boolean).join(" · ")} />
        <Row label="소관" value={law.fact.dept_name} />
        <Row
          label="공포 → 시행"
          value={`${law.fact.promulgation_date ? formatDot(law.fact.promulgation_date) : "—"} → ${formatDot(law.fact.effective_date)}`}
        />
        {law.fact.expiry_date && <Row label="효력 종료" value={formatDot(law.fact.expiry_date)} />}
      </dl>

      {hasDiff ? <DiffTable rows={law.diff} /> : <DiffUnavailable />}

      {law.ai && (
        <section className="mt-8">
          <h2 className="text-title">해설</h2>
          <div className="mt-3">
            <AIBlock>
              {law.ai.summary.split("\n").map((line, i) => (
                <p key={i} className={i > 0 ? "mt-2" : undefined}>
                  {line}
                </p>
              ))}
            </AIBlock>
          </div>
        </section>
      )}

      {law.articles.length > 0 && (
        <section className="mt-8">
          <h2 className="text-title">조문</h2>
          <div className="mt-3 space-y-4">
            {law.articles.map((article) => (
              <div key={article.article_label}>
                <p className="text-caption text-muted">
                  {article.article_label}
                  {article.title && ` (${article.title})`}
                </p>
                <p className="mt-1 whitespace-pre-line text-body">{article.content}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      {law.fact.source_url && (
        <p className="mt-8">
          <a
            href={law.fact.source_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-[44px] items-center rounded-lg border border-border px-4 text-caption text-brand hover:border-brand"
          >
            법령 원문 보기
          </a>
        </p>
      )}

      <ReactionButtons
        targetType="law"
        targetId={law.fact.law_id}
        initialLikes={law.reactions.likes}
        initialDislikes={law.reactions.dislikes}
      />
      <ShareSheet
        title={law.ai?.easy_name ?? law.fact.official_name}
        oneLiner={law.ai?.one_liner}
      />
    </article>
  );
}

function Row({ label, value }: { label: string; value?: string | null }) {
  if (!value) return null;
  return (
    <>
      <dt className="text-muted">{label}</dt>
      <dd className="text-text">{value}</dd>
    </>
  );
}

