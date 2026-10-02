import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AIBlock } from "@/components/AIDisclaimer";
import { BillTimeline, ProposerBlock } from "@/components/BillBlocks";
import { ReactionButtons } from "@/components/ReactionButtons";
import { ShareSheet } from "@/components/ShareSheet";
import { StatusBadge } from "@/components/StatusBadge";
import { apiSafe } from "@/lib/api";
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

  const status = billStatusView(bill.fact.status);

  return (
    <article className="mx-auto max-w-2xl">
      <StatusBadge status={status} />

      <h1 className="mt-3 text-display sm:text-display-lg">
        {bill.ai?.easy_name ?? bill.fact.official_name}
      </h1>
      {bill.ai && <p className="mt-2 text-body-lg text-muted">{bill.ai.one_liner}</p>}

      <section className="mt-6">
        <h2 className="sr-only">기본 정보</h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-caption">
          <Row label="정식명칭" value={bill.fact.official_name} />
          <Row label="의안번호" value={bill.fact.bill_no} />
          <Row label="발의일" value={formatDot(bill.fact.propose_date)} />
          <Row label="소관위원회" value={bill.fact.committee} />
          <Row label="상태" value={status.label} />
        </dl>
      </section>

      <ProposerBlock proposers={bill.proposers} fallback={bill.fact.proposer} />

      {/* '대안반영폐기'는 실패가 아니라 다른 법안에 흡수된 것이다. 문구를 따로 쓴다. */}
      {bill.fact.status === "alternative" && (
        <p className="mt-4 rounded-lg border border-border bg-sunken px-4 py-3 text-body text-muted">
          이 법안은 폐기된 것이 아니라 다른 법안에 내용이 반영되어 통합되었습니다.
        </p>
      )}

      {bill.ai ? (
        <section className="mt-8">
          <h2 className="text-title">AI 해설</h2>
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
      ) : (
        // 제안이유가 없으면 요약을 만들지 않는다. 억지로 생성하면 환각이 난다.
        <p className="mt-8 text-body text-muted">
          이 법안은 제안이유가 공개되지 않아 해설을 제공하지 않습니다. 원문을 확인해 주세요.
        </p>
      )}

      {bill.proposal_reason && (
        <section className="mt-8">
          <h2 className="text-title">제안이유 및 주요내용</h2>
          <p className="mt-3 whitespace-pre-line text-body">{bill.proposal_reason}</p>
        </section>
      )}

      <BillTimeline fact={bill.fact} timeline={bill.timeline ?? []} />

      {bill.fact.source_url && (
        <p className="mt-8">
          <a
            href={bill.fact.source_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-[44px] items-center rounded-lg border border-border px-4 text-caption text-brand hover:border-brand"
          >
            의안 원문 보기
          </a>
        </p>
      )}

      <ReactionButtons
        targetType="bill"
        targetId={bill.fact.bill_id}
        initialLikes={bill.reactions.likes}
        initialDislikes={bill.reactions.dislikes}
      />
      <ShareSheet
        title={bill.ai?.easy_name ?? bill.fact.official_name}
        oneLiner={bill.ai?.one_liner}
        imagePath={captureImagePath("bill", bill.fact.bill_id)}
        imageFileName={captureFileName(bill.fact.official_name, bill.fact.propose_date)}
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
