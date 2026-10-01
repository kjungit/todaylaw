import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AIBlock } from "@/components/AIDisclaimer";
import { DiffTable, DiffUnavailable } from "@/components/DiffTable";
import { LawHistory, RelatedLaws } from "@/components/LawRelations";
import { ReactionButtons } from "@/components/ReactionButtons";
import { ShareSheet } from "@/components/ShareSheet";
import { StatusBadge } from "@/components/StatusBadge";
import { apiSafe } from "@/lib/api";
import { captureFileName, captureImagePath, ogImagePath } from "@/lib/share-image";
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
    // 링크 미리보기 카드 (docs/07 2절). 카카오는 스크랩 방식이라 og:image 를 그대로 쓴다.
    openGraph: {
      title,
      description,
      type: "article",
      images: [{ url: ogImagePath("law", id), width: 1200, height: 630 }],
    },
    twitter: { card: "summary_large_image", title, description, images: [ogImagePath("law", id)] },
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
      <p className="flex items-baseline gap-2">
        <StatusBadge status={status} />
        {law.fact.law_type && <span className="text-micro text-muted">{law.fact.law_type}</span>}
        <time className="tnum ml-auto text-micro text-muted" dateTime={law.fact.effective_date}>
          {formatDot(law.fact.effective_date)}
        </time>
      </p>

      {/* 큰 제목은 AI 가 만든 쉬운 이름. AI 요약이 없으면 정식명칭이 그대로 제목이 된다. */}
      <h1 className="mt-3 text-display sm:text-display-lg">
        {law.ai?.easy_name ?? law.fact.official_name}
      </h1>
      {/* 정식명칭은 접지 않는다 — 법령 정보라 정확한 이름이 숨으면 신뢰가 떨어진다. */}
      {law.ai && <p className="mt-1 text-caption text-muted">{law.fact.official_name}</p>}
      <p className="mt-1 text-caption text-muted">
        {[law.fact.revision_type, law.fact.dept_name].filter(Boolean).join(" · ")}
      </p>
      {law.ai && <p className="mt-4 text-body-lg">{law.ai.one_liner}</p>}

      {/* 사실 데이터 — AI 가 건드리지 않는 값들 */}
      <p className="tnum mt-4 text-caption text-muted">
        공포 {law.fact.promulgation_date ? formatDot(law.fact.promulgation_date) : "—"} → 시행{" "}
        {formatDot(law.fact.effective_date)}
        {law.fact.expiry_date && ` · 효력 종료 ${formatDot(law.fact.expiry_date)}`}
      </p>

      {hasDiff ? <DiffTable rows={law.diff} /> : <DiffUnavailable rawClauses={law.raw_clauses ?? []} />}

      {law.ai && (
        <section className="mt-8">
          <h2 className="text-title">AI 해설</h2>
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

      {/* 배포 직후엔 데이터 캐시에 이전 스키마 응답이 남아 있을 수 있다 — 없는 필드는 빈 값으로. */}
      <RelatedLaws
        parents={law.related?.parents ?? []}
        subordinates={law.related?.children ?? []}
      />
      <LawHistory history={law.history ?? []} />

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
        imagePath={captureImagePath("law", law.fact.law_id)}
        imageFileName={captureFileName(law.fact.official_name, law.fact.effective_date)}
      />
    </article>
  );
}
