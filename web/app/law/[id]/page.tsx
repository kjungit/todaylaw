import { ExternalLink, Sparkles } from "lucide-react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AIBlock } from "@/components/AIDisclaimer";
import { DiffUnavailable } from "@/components/DiffTable";
import { InitialAvatar } from "@/components/feed/Avatar";
import { Columns } from "@/components/feed/Columns";
import { DetailHeader } from "@/components/feed/DetailHeader";
import { DiffView } from "@/components/feed/DiffView";
import { PostActions } from "@/components/feed/PostActions";
import { LawHistory, RelatedLaws } from "@/components/LawRelations";
import { ShareSheet } from "@/components/ShareSheet";
import { Badge } from "@/components/ui/badge";
import { apiSafe } from "@/lib/api";
import { hashColor, initials } from "@/lib/avatar";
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

  const { fact } = law;
  const status = lawStatusView(fact.effective_date, fact.revision_type);
  const hasDiff = law.diff.length > 0;
  const title = law.ai?.easy_name ?? fact.official_name;
  const related = (
    <>
      <RelatedLaws parents={law.related?.parents ?? []} subordinates={law.related?.children ?? []} />
      <LawHistory history={law.history ?? []} />
    </>
  );

  return (
    <Columns aside={<div className="space-y-4 [&>section]:mt-0">{related}</div>}>
      <DetailHeader title="시행 법령" backHref={`/?date=${fact.effective_date}`} />

      <article>
        <header className="border-b border-border px-4 pb-4 pt-4">
          <div className="flex items-center gap-3">
            <InitialAvatar text={initials(fact.dept_name)} color={hashColor(fact.dept_name)} />
            <div className="min-w-0">
              <p className="truncate text-body font-bold">{fact.dept_name ?? "소관부처 미상"}</p>
              <p className="flex items-center gap-1.5 text-caption">
                <span className={TONE[status.tone]}>{status.label}</span>
                {fact.law_type && <Badge variant="secondary" className="rounded-md px-1.5 py-0 text-[11px]">{fact.law_type}</Badge>}
                {fact.revision_type && <Badge variant="outline" className="rounded-md px-1.5 py-0 text-[11px]">{fact.revision_type}</Badge>}
              </p>
            </div>
          </div>

          {/* 큰 제목은 AI 쉬운 이름, 없으면 정식명칭. 정식명칭은 접지 않는다. */}
          <h1 className="mt-4 text-title-lg font-extrabold sm:text-display">{title}</h1>
          {law.ai && <p className="mt-1 text-caption text-muted">{fact.official_name}</p>}
          {law.ai && (
            <p className="mt-3 flex gap-2 text-body-lg">
              <Sparkles className="mt-1 h-4 w-4 shrink-0 text-brand" aria-label="AI 요약" />
              {law.ai.one_liner}
            </p>
          )}

          <dl className="tnum mt-4 flex flex-wrap gap-x-5 gap-y-1 text-caption text-muted">
            <div className="flex gap-1.5">
              <dt>공포</dt>
              <dd className="text-text">{fact.promulgation_date ? formatDot(fact.promulgation_date) : "—"}</dd>
            </div>
            <div className="flex gap-1.5">
              <dt>시행</dt>
              <dd className="font-semibold text-text">{formatDot(fact.effective_date)}</dd>
            </div>
            {fact.expiry_date && (
              <div className="flex gap-1.5">
                <dt>효력 종료</dt>
                <dd className="text-text">{formatDot(fact.expiry_date)}</dd>
              </div>
            )}
            {hasDiff && (
              <div className="flex gap-1.5">
                <dt>바뀐 곳</dt>
                <dd className="font-semibold text-text">{law.diff.length}곳</dd>
              </div>
            )}
          </dl>

          <div className="mt-3 flex items-center justify-between border-t border-border pt-2">
            <PostActions
              targetType="law"
              targetId={fact.law_id}
              likes={law.reactions.likes}
              dislikes={law.reactions.dislikes}
              sharePath={`/law/${fact.law_id}`}
              shareTitle={title}
              size="lg"
            />
            {fact.source_url && (
              <a
                href={fact.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded-full border border-border px-3 py-1.5 text-caption font-semibold hover:bg-sunken"
              >
                원문 <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
        </header>

        {law.ai && (
          <section className="border-b border-border px-4 py-5">
            <h2 className="text-title font-extrabold">AI 해설</h2>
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

        {hasDiff ? (
          <DiffView rows={law.diff} />
        ) : (
          <div className="border-b border-border px-4 pb-5">
            <DiffUnavailable rawClauses={law.raw_clauses ?? []} />
          </div>
        )}

        {/* 넓은 화면에서는 오른쪽 사이드바에, 좁은 화면에서는 본문 아래에 */}
        <div className="px-4 pb-6 lg:hidden">{related}</div>

        <div className="px-4 pb-10">
          <ShareSheet
            title={title}
            oneLiner={law.ai?.one_liner}
            imagePath={captureImagePath("law", fact.law_id)}
            imageFileName={captureFileName(fact.official_name, fact.effective_date)}
          />
        </div>
      </article>
    </Columns>
  );
}

const TONE: Record<string, string> = {
  effective: "font-semibold text-effective",
  upcoming: "font-semibold text-upcoming",
  discarded: "font-semibold text-discarded",
  proposed: "font-semibold text-proposed",
  neutral: "text-muted",
};
