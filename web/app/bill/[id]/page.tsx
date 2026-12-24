import { ChevronDown, ChevronRight, ExternalLink, Image as ImageIcon } from "lucide-react";
import Link from "next/link";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { BillSteps } from "@/components/aside/Widgets";
import { InitialAvatar } from "@/components/feed/Avatar";
import { Columns } from "@/components/feed/Columns";
import { PageHeader } from "@/components/feed/PageHeader";
import { DetailActions } from "@/components/feed/PostActions";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { ConcernsPaper, TONE } from "@/components/ToneCard";
import { BigButton, ThreadSection } from "@/components/feed/Thread";
import { ExpandText } from "@/components/ExpandText";
import { ImpactTag } from "@/components/ImpactTag";
import { NoticeBox } from "@/components/Notice";
import { PartyBadge } from "@/components/PartyBadge";
import { SharePanel } from "@/components/ShareSheet";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { JsonLd } from "@/components/JsonLd";
import { ViewBeacon } from "@/components/ViewBeacon";
import { VoteSection } from "@/components/VoteSection";
import { apiOrNull } from "@/lib/api";
import { billStatusView, formatDot, formatFull, formatMonthDay, formatShort, noticeLeft } from "@/lib/format";
import { partyColor } from "@/lib/party";
import { ogImagePath } from "@/lib/share-image";
import { billShare } from "@/lib/share-paths";
import { breadcrumb } from "@/lib/seo";
import { SITE_URL } from "@/lib/site";
import type { BillDetail, BillStatus, BillTimelineEntry, TargetLaw } from "@/lib/types";
import { cn } from "@/lib/utils";

export const revalidate = 3600;

async function getBill(id: string): Promise<BillDetail | null> {
  return apiOrNull<BillDetail>(`/api/items/bill/${id}`);
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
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
    alternates: { canonical: `/bill/${id}` },
    openGraph: {
      title,
      description,
      type: "article",
      images: [{ url: ogImagePath("bill", id), width: 1200, height: 630 }],
    },
    twitter: { card: "summary_large_image", title, description, images: [ogImagePath("bill", id)] },
  };
}

const COMMITTEE: BillStatus[] = ["in_committee", "in_legislation"];
const PLENARY: BillStatus[] = ["passed", "rejected", "promulgated"];
// 본회의까지 가지 않고 끝나는 상태. '대안반영폐기'는 실패가 아니라 다른 법안에 흡수된 것이다.
const ENDED: BillStatus[] = ["alternative", "discarded", "withdrawn"];
const CO_PREVIEW = 3;

/** 법안 상세 (BillFeed / DeskBill) — 대표발의자 히어로 + 스레드(공동발의 → AI 해설 → 제안이유 → 본회의 표결 → 진행 경과). */
export default async function BillPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const bill = await getBill(id);
  if (!bill) notFound();

  const { fact } = bill;
  const title = bill.ai?.easy_name ?? fact.official_name;
  const share = billShare(bill);
  const primary = bill.proposers.find((p) => p.is_primary) ?? null;
  const co = bill.proposers.filter((p) => !p.is_primary);
  const author = primary ? `${primary.member_name} 의원` : fact.proposer ?? "발의자 미상";
  const status = billStatusView(fact.status);
  const reason = bill.proposal_reason?.replace(/\n\s*\n(\s*\n)+/g, "\n\n").trim();

  return (
    <Columns
      aside={
        <>
          <SharePanel info={share} />
          <BillSteps />
        </>
      }
    >
      <PageHeader title="법안" titleAs="p" backHref="/bills" />
      <ViewBeacon targetType="bill" targetId={fact.bill_id} />
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "Legislation",
          name: fact.official_name,
          alternateName: bill.ai?.easy_name,
          description: bill.ai?.one_liner,
          legislationType: "법률안",
          legislationJurisdiction: "KR",
          legislationIdentifier: fact.bill_no ?? undefined,
          legislationDate: fact.propose_date,
          legislationLegalForce: "NotInForce",
          legislationPassedBy: { "@type": "GovernmentOrganization", name: "대한민국 국회" },
          url: `${SITE_URL}/bill/${fact.bill_id}`,
          sameAs: fact.source_url ?? undefined,
        }}
      />
      <JsonLd
        data={breadcrumb([
          { name: "오늘의 법", path: "/" },
          { name: "발의 법안", path: "/bills" },
          { name: fact.official_name, path: `/bill/${fact.bill_id}` },
        ])}
      />

      <article className="flex flex-col gap-3 px-4 pt-4">
        {/* 상단 요약 — 피드 카드와 같은 색 면 카드(발의 = 초록). 살펴볼 점은 흰 종이 상자 */}
        <div className={cn("flex flex-col rounded-[24px] border px-5 pb-5 pt-4", TONE.bill.surface)}>
          <div className="flex items-center gap-2.5">
            <span className="relative shrink-0">
              <InitialAvatar
                text={primary ? primary.member_name.slice(0, 1) : author.slice(0, 2)}
                size={44}
                className={TONE.bill.dot}
              />
            </span>
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="truncate text-[15px] font-bold">
                {author}
                {co.length > 0 && <span className="font-medium text-muted"> 외 {co.length}인</span>}
              </span>
              <span className="flex min-w-0 items-center gap-1.5 text-[13px] text-muted">
                {primary?.party && <PartyBadge party={primary.party} />}
                <span className="shrink-0">{primary ? "대표발의" : fact.proposer_kind}</span>
              </span>
            </span>
            <span className="shrink-0 rounded-full border border-proposed px-2.5 py-[3px] text-[12px] font-bold text-proposed">
              {fact.status === "received" || fact.status === "in_committee" ? "발의" : status.label}
            </span>
          </div>

          <h1 className="mt-4 text-[26px] font-extrabold leading-[1.3] tracking-[-0.035em]">{title}</h1>
          {bill.ai && (
            <>
              <p className="mt-3 flex items-center gap-2 text-[12px] font-bold text-proposed">
                한 줄 정리 · AI
                <ImpactTag impact={bill.ai.impact} />
              </p>
              <p className="mt-1 text-[17px] font-semibold leading-[1.55] text-text/85">{bill.ai.one_liner}</p>
              {bill.ai.concerns && <ConcernsPaper large className="mt-4" text={bill.ai.concerns} />}
            </>
          )}
          <p className="tnum mt-4 text-[14px] text-muted">
            {bill.ai && <span className="block text-[13px]">{fact.official_name}</span>}
            {[`${formatDot(fact.propose_date)} 발의`, fact.bill_no && `의안번호 ${fact.bill_no}`, fact.committee]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>

        <DetailActions
          targetType="bill"
          targetId={fact.bill_id}
          likes={bill.reactions.likes}
          dislikes={bill.reactions.dislikes}
          share={share}
          sourceUrl={fact.source_url}
          sourceLabel="의안 원문"
        />
        <NoticeBox billId={fact.bill_id} end={fact.notice_end_date} />
      </article>

      {fact.status === "alternative" && (
        <p className="mx-4 mt-3 rounded-[14px] bg-sunken px-3.5 py-3 text-[14px]">
          이 법안은 폐기된 것이 아니라 다른 법안에 내용이 반영되어 통합되었어요.
        </p>
      )}

      <div className="flex flex-col px-4 pt-3.5">
        {bill.target && (
          <ThreadSection tone="bill" label="대상" title="고치려는 법" sub={TARGET_KIND[bill.target.kind] ?? bill.target.kind}>
            <TargetCard target={bill.target} />
          </ThreadSection>
        )}
        {co.length > 0 && (
          <ThreadSection tone="bill" label="공동" title="공동발의" sub={`${co.length}인`}>
            <div className="flex items-center">
              {co.slice(0, CO_PREVIEW).map((p, i) => (
                <InitialAvatar
                  key={p.member_name}
                  text={p.member_name.slice(0, 1)}
                  size={32}
                  className={cn("border-2 border-bg", i > 0 && "-ml-2.5")}
                />
              ))}
              <span className="ml-2 min-w-0 truncate text-[14px] text-muted">
                {co.slice(0, CO_PREVIEW).map((p) => p.member_name).join(" · ")}
                {co.length > CO_PREVIEW && ` 외 ${co.length - CO_PREVIEW}명`}
              </span>
            </div>
            {co.length > CO_PREVIEW && (
              <Collapsible>
                <CollapsibleTrigger className="group inline-flex h-9 items-center gap-1 rounded-full border border-border px-3.5 text-[13px] font-semibold hover:bg-sunken">
                  전체 보기
                  <ChevronDown className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180" />
                </CollapsibleTrigger>
                <CollapsibleContent>
                  <ul className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 sm:grid-cols-3">
                    {co.map((p) => (
                      <li key={p.member_name} className="flex items-center gap-1.5 text-[14px]">
                        <span
                          className="h-2 w-2 shrink-0 rounded-full"
                          style={{ backgroundColor: partyColor(p.party) }}
                          title={p.party ?? undefined}
                        />
                        {p.member_name}
                        {p.party && <span className="truncate text-[12px] text-muted">{p.party}</span>}
                      </li>
                    ))}
                  </ul>
                </CollapsibleContent>
              </Collapsible>
            )}
          </ThreadSection>
        )}

        {bill.ai && (
          <ThreadSection tone="bill" label="AI" title="AI 해설" sub="제안이유 기반">
            <div className="flex flex-col gap-2 text-[15px] leading-[1.65]">
              {bill.ai.impact && (
                <span className="self-start">
                  <ImpactTag impact={bill.ai.impact} size={12} />
                </span>
              )}
              {bill.ai.summary.split("\n").filter(Boolean).map((line, i) => (
                <p key={i}>{line}</p>
              ))}
            </div>
            <p className="text-[12px] text-muted">참고용이며 법적 효력이 없습니다</p>
          </ThreadSection>
        )}

        <ThreadSection tone="bill" label="원문" title="제안이유 및 주요내용" sub="의안 원문">
          {reason ? (
            <ExpandText text={reason} />
          ) : (
            <p className="text-[14px] text-muted">제안이유가 아직 공개되지 않았어요. 원문을 확인해 주세요.</p>
          )}
        </ThreadSection>

        {bill.vote && (
          <ThreadSection tone="bill" label="표결" title="본회의 표결" sub={`재적 ${bill.vote.member_total ?? "-"}명`}>
            <VoteSection vote={bill.vote} />
          </ThreadSection>
        )}

        <ThreadSection tone="bill" label="경과" title="진행 경과" last>
          <Progress status={fact.status} propose={fact.propose_date} procDate={fact.proc_date ?? null} timeline={bill.timeline ?? []} />
          {fact.notice_end_date && !noticeLeft(fact.notice_end_date) && (
            <p className="tnum text-[13px] text-muted">국회 입법예고 의견 접수 · {formatMonthDay(fact.notice_end_date)} 마감</p>
          )}
        </ThreadSection>
      </div>

      <div className="flex flex-col gap-2 px-4 pb-5 pt-1">
        {bill.ai && (
          <BigButton href={share.cardPath!} outline>
            <ImageIcon className="h-[18px] w-[18px]" strokeWidth={1.8} />
            카드뉴스 만들기
          </BigButton>
        )}
        {fact.source_url && (
          <BigButton href={fact.source_url} external>
            의안 원문 보기
            <ExternalLink className="h-4 w-4" strokeWidth={2} />
          </BigButton>
        )}
      </div>

      <div className="border-t border-border">
        <SiteFooter source="bill" />
      </div>
    </Columns>
  );
}

const TARGET_KIND: Record<string, string> = { 일부개정: "일부를 고치는 안", 전부개정: "전부를 새로 쓰는 안", 폐지: "없애는 안" };

/** 고치려는 법 — 이 서비스에 있는 법령이면 상세로, 없으면 법제처 원문으로. */
function TargetCard({ target }: { target: TargetLaw }) {
  const cls = "flex items-center gap-3 rounded-[14px] border border-border px-3.5 py-3 hover:bg-sunken/60";
  const body = (
    <>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-[13px] text-muted">{target.law_id ? "법령 상세 보기" : "국가법령정보센터에서 보기"}</span>
        <span className="text-[15px] font-semibold">{target.name}</span>
      </span>
      {target.law_id ? (
        <ChevronRight className="h-4 w-4 shrink-0 text-muted" strokeWidth={2} />
      ) : (
        <ExternalLink className="h-4 w-4 shrink-0 text-muted" strokeWidth={2} />
      )}
    </>
  );
  return target.law_id ? (
    <Link href={`/law/${target.law_id}`} className={cls}>
      {body}
    </Link>
  ) : (
    <a href={`https://www.law.go.kr/법령/${encodeURIComponent(target.name)}`} target="_blank" rel="noreferrer" className={cls}>
      {body}
    </a>
  );
}

/** 3단 진행 막대 — 발의 → 위원회 심사 → 본회의. 상태 이력(bill_status_log)에서 날짜를 찾는다. */
function Progress({
  status,
  propose,
  procDate,
  timeline,
}: {
  status: BillStatus;
  propose: string;
  procDate: string | null;
  timeline: BillTimelineEntry[];
}) {
  const dateOf = (statuses: BillStatus[]) =>
    timeline.find((e) => statuses.includes(e.status) && e.changed_at)?.changed_at ?? null;
  const atPlenary = PLENARY.includes(status);
  const atCommittee = atPlenary || COMMITTEE.includes(status) || !!dateOf(COMMITTEE);
  const steps = [
    { label: "발의", date: propose, on: true },
    { label: "위원회 심사", date: dateOf(COMMITTEE), on: atCommittee },
    {
      label: atPlenary ? `본회의 · ${billStatusView(status).label}` : "본회의",
      date: dateOf(PLENARY) ?? (atPlenary ? procDate : null),
      on: atPlenary,
    },
  ];
  return (
    <>
      <div className="flex gap-1">
        {steps.map((s) => (
          <div key={s.label} className="flex flex-1 flex-col gap-1.5">
            <span className={cn("h-1 rounded-full", s.on ? "bg-proposed" : "bg-border")} />
            <span className={cn("text-[13px]", s.on ? "font-bold" : "text-muted")}>{s.label}</span>
            {s.date && <span className="tnum text-[12px] text-muted">{formatShort(s.date)}</span>}
          </div>
        ))}
      </div>
      {ENDED.includes(status) && (
        <p className="text-[13px] text-muted">
          {billStatusView(status).label}
          {procDate && ` · ${formatDot(procDate)}`}
        </p>
      )}
    </>
  );
}
