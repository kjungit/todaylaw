import { ExternalLink, Sparkles } from "lucide-react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AIBlock } from "@/components/AIDisclaimer";
import { BillTimeline, ProposerBlock } from "@/components/BillBlocks";
import { InitialAvatar } from "@/components/feed/Avatar";
import { Columns } from "@/components/feed/Columns";
import { DetailHeader } from "@/components/feed/DetailHeader";
import { PostActions } from "@/components/feed/PostActions";
import { ShareSheet } from "@/components/ShareSheet";
import { apiSafe } from "@/lib/api";
import { partyColor } from "@/lib/party";
import { captureFileName, captureImagePath, ogImagePath } from "@/lib/share-image";
import { billStatusView, formatDot, formatFull } from "@/lib/format";
import type { BillDetail } from "@/lib/types";

export const revalidate = 3600;

async function getBill(id: string): Promise<BillDetail | null> {
  return apiSafe<BillDetail | null>(`/api/items/bill/${id}`, null);
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const bill = await getBill(id);
  if (!bill) return { title: "찾을 수 없음" };

  const title = bill.ai?.easy_name ?? bill.fact.official_name;
  const description = bill.ai?.one_liner
    ? `${bill.ai.one_liner} · ${bill.fact.official_name}`
    : `${bill.fact.official_name} · ${formatFull(bill.fact.propose_date)} 발의`;

  return {
    title,
    description,
    // 링크 미리보기 카드 (docs/07 2절). 카카오는 스크랩 방식이라 og:image 를 그대로 쓴다.
    openGraph: {
      title,
      description,
      type: "article",
      images: [{ url: ogImagePath("bill", id), width: 1200, height: 630 }],
    },
    twitter: { card: "summary_large_image", title, description, images: [ogImagePath("bill", id)] },
  };
}

export default async function BillPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const bill = await getBill(id);
  if (!bill) notFound();

  const { fact } = bill;
  const status = billStatusView(fact.status);
  const title = bill.ai?.easy_name ?? fact.official_name;
  const primary = bill.proposers.find((p) => p.is_primary) ?? bill.proposers[0];
  const color = primary ? partyColor(primary.party) : "#6B6B6B";
  const author = primary?.member_name ?? fact.proposer ?? "발의자 미상";

  const side = (
    <>
      <BillTimeline fact={fact} timeline={bill.timeline ?? []} />
      <ProposerBlock proposers={bill.proposers} fallback={fact.proposer} />
    </>
  );

  return (
    <Columns aside={<div className="space-y-4 rounded-2xl border border-border p-4 [&>section]:mt-0">{side}</div>}>
      <DetailHeader title="발의 법안" backHref="/bills" />

      <article>
        <header className="border-b border-border px-4 pb-4 pt-4">
          <div className="flex items-center gap-3">
            <InitialAvatar
              text={primary ? author.slice(0, 1) : author.slice(0, 2)}
              color={color}
              ring={primary ? color : undefined}
            />
            <div className="min-w-0">
              <p className="flex items-center gap-1.5 text-body font-bold">
                {author}
                {primary?.party && (
                  <span className="rounded px-1.5 text-[11px] font-semibold text-white" style={{ backgroundColor: color }}>
                    {primary.party}
                  </span>
                )}
                {bill.proposers.length > 1 && (
                  <span className="text-caption font-medium text-muted">외 {bill.proposers.length - 1}인</span>
                )}
              </p>
              <p className="text-caption text-muted">
                <time className="tnum" dateTime={fact.propose_date}>{formatDot(fact.propose_date)}</time> 발의 ·{" "}
                <span className="font-semibold text-text">{status.label}</span>
              </p>
            </div>
          </div>

          <h1 className="mt-4 text-title-lg font-extrabold sm:text-display">{title}</h1>
          {bill.ai && <p className="mt-1 text-caption text-muted">{fact.official_name}</p>}
          {bill.ai && (
            <p className="mt-3 flex gap-2 text-body-lg">
              <Sparkles className="mt-1 h-4 w-4 shrink-0 text-brand" aria-label="AI 요약" />
              {bill.ai.one_liner}
            </p>
          )}

          <dl className="tnum mt-4 flex flex-wrap gap-x-5 gap-y-1 text-caption text-muted">
            {fact.bill_no && (
              <div className="flex gap-1.5">
                <dt>의안번호</dt>
                <dd className="text-text">{fact.bill_no}</dd>
              </div>
            )}
            {fact.committee && (
              <div className="flex gap-1.5">
                <dt>소관위</dt>
                <dd className="text-text">{fact.committee}</dd>
              </div>
            )}
          </dl>

          <div className="mt-3 flex items-center justify-between border-t border-border pt-2">
            <PostActions
              targetType="bill"
              targetId={fact.bill_id}
              likes={bill.reactions.likes}
              dislikes={bill.reactions.dislikes}
              sharePath={`/bill/${fact.bill_id}`}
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

        {/* '대안반영폐기'는 실패가 아니라 다른 법안에 흡수된 것이다. 문구를 따로 쓴다. */}
        {fact.status === "alternative" && (
          <p className="border-b border-border bg-sunken/60 px-4 py-3 text-body">
            이 법안은 폐기된 것이 아니라 다른 법안에 내용이 반영되어 통합되었습니다.
          </p>
        )}

        {bill.ai && (
          <section className="border-b border-border px-4 py-5">
            <h2 className="text-title font-extrabold">AI 해설</h2>
            <div className="mt-3">
              <AIBlock>
                {bill.ai.summary.split("\n").map((line, i) => (
                  <p key={i} className={i > 0 ? "mt-2" : undefined}>
                    {line}
                  </p>
                ))}
              </AIBlock>
            </div>
          </section>
        )}

        {bill.proposal_reason ? (
          <section className="border-b border-border px-4 py-5">
            <h2 className="text-title font-extrabold">제안이유 및 주요내용</h2>
            <p className="mt-3 whitespace-pre-line text-body leading-7">
              {bill.proposal_reason.replace(/\n\s*\n(\s*\n)+/g, "\n\n").trim()}
            </p>
          </section>
        ) : (
          <p className="border-b border-border px-4 py-5 text-body text-muted">
            제안이유가 아직 공개되지 않았습니다. 원문을 확인해 주세요.
          </p>
        )}

        <div className="space-y-2 px-4 pb-6 lg:hidden">{side}</div>

        <div className="px-4 pb-10">
          <ShareSheet
            title={title}
            oneLiner={bill.ai?.one_liner}
            imagePath={captureImagePath("bill", fact.bill_id)}
            imageFileName={captureFileName(fact.official_name, fact.propose_date)}
          />
        </div>
      </article>
    </Columns>
  );
}
