import { ChevronDown, ExternalLink, Image as ImageIcon } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { SameDay } from "@/components/aside/Widgets";
import { InitialAvatar } from "@/components/feed/Avatar";
import { Columns } from "@/components/feed/Columns";
import { DIFF_INLINE, DiffView } from "@/components/feed/DiffView";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { PageHeader } from "@/components/feed/PageHeader";
import { DetailActions } from "@/components/feed/PostActions";
import { SiteFooter } from "@/components/feed/SiteFooter";
import { ConcernsPaper, TONE } from "@/components/ToneCard";
import { BigButton, ThreadSection } from "@/components/feed/Thread";
import { ImpactTag } from "@/components/ImpactTag";
import { PartyBadge } from "@/components/PartyBadge";
import { SharePanel } from "@/components/ShareSheet";
import { JsonLd } from "@/components/JsonLd";
import { PendingSwap } from "@/components/NavPending";
import { DetailBodySkeleton } from "@/components/feed/Skeletons";
import { ViewBeacon } from "@/components/ViewBeacon";
import { apiOrNull } from "@/lib/api";
import { initials } from "@/lib/avatar";
import { billStatusView, formatDot, formatFull, formatSlash, isIsoDate, lawBadge, todayIso } from "@/lib/format";
import { ogImagePath } from "@/lib/share-image";
import { lawPath, lawShare } from "@/lib/share-paths";
import { breadcrumb } from "@/lib/seo";
import { SITE_URL } from "@/lib/site";
import type { BillItem, LawDetail, RelatedLaw } from "@/lib/types";
import { cn } from "@/lib/utils";

export const revalidate = 3600;

type Props = { params: Promise<{ id: string }>; searchParams: Promise<{ on?: string }> };

/** `?on=` 은 그날 시행 버전 (조항별로 여러 날 시행되거나 지난 버전). 없으면 현행. */
async function versionOf(searchParams: Props["searchParams"]): Promise<string | null> {
  const on = (await searchParams).on;
  return on && isIsoDate(on) ? on : null;
}

async function getLaw(id: string, on: string | null): Promise<LawDetail | null> {
  // 비교표는 앞의 DIFF_INLINE 행만 — 나머지는 /law/[id]/diff 에서 쪽을 나눠 본다
  const version = on ? `&on=${on}` : "";
  return apiOrNull<LawDetail>(`/api/items/law/${id}?diff_limit=${DIFF_INLINE}${version}`);
}

/**
 * OG 태그를 SSR 로 주입한다. 이게 없으면 어디에 공유해도 링크가 밋밋하게 나간다.
 * og:title 에는 AI 가 만든 쉬운 이름을, 정식 법령명은 description 에 붙인다.
 */
export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  const { id } = await params;
  const on = await versionOf(searchParams);
  const law = await getLaw(id, on);
  if (!law) return { title: "찾을 수 없음" };

  const title = law.ai?.easy_name ?? law.fact.official_name;
  const description = law.ai?.one_liner
    ? `${law.ai.one_liner} · ${law.fact.official_name}`
    : `${law.fact.official_name} (${law.fact.revision_type ?? "개정"}) · ${formatFull(law.fact.effective_date)} 시행`;

  return {
    title,
    description,
    // 버전(?on=)마다 주소가 달라도 검색엔진에는 법령 하나로
    alternates: { canonical: `/law/${id}` },
    openGraph: {
      title,
      description,
      type: "article",
      images: [{ url: ogImagePath("law", id, on), width: 1200, height: 630 }],
    },
    twitter: { card: "summary_large_image", title, description, images: [ogImagePath("law", id, on)] },
  };
}

/** 법령 상세 (LawFeed / DeskLaw / LawMinimal) — 히어로 + 스레드(비교 → AI 해설 → 관련 → 이력). */
export default async function LawPage({ params, searchParams }: Props) {
  const { id } = await params;
  const law = await getLaw(id, await versionOf(searchParams));
  if (!law) notFound();

  const today = todayIso();
  const { fact } = law;
  const title = law.ai?.easy_name ?? fact.official_name;
  const badge = lawBadge(fact.effective_date, fact.revision_type, today);
  const deptCode = fact.dept_code?.split(",")[0];
  const share = lawShare(law);
  const related = [...(law.related?.parents ?? []), ...(law.related?.children ?? [])];
  const history = law.history ?? [];
  // is_current 는 '마지막 버전'이라 시행 예정일 수 있다 — 표시는 오늘 날짜로 다시 가른다
  const inForce = history.map((h) => h.effective_date).filter((d) => d <= today).sort().at(-1);
  const hasDiff = law.diff.length > 0;
  const raw = law.raw_clauses ?? [];

  // 스레드 단락을 순서대로 모은 뒤, 마지막 단락만 세로줄을 뺀다.
  // AI 해설이 먼저다 — 읽는 사람이 원하는 건 "그래서 뭐가 바뀌는데?"의 답이고,
  // 조문 대비 원문은 근거라서 접어 두고 필요할 때 펼친다.
  const sections: { key: string; node: (last: boolean) => React.ReactNode }[] = [];
  if (law.ai) {
    const ai = law.ai;
    sections.push({
      key: "ai",
      node: (last) => (
        <ThreadSection tone="law" label="AI" title="AI 해설" sub="AI 작성" last={last}>
          <div className="flex flex-col gap-2 text-[15px] leading-[1.65]">
            {ai.impact && (
              <span className="self-start">
                <ImpactTag impact={ai.impact} size={12} />
              </span>
            )}
            {ai.summary.split("\n").filter(Boolean).map((line, i) => (
              <p key={i}>{line}</p>
            ))}
          </div>
          <p className="text-[12px] text-muted">참고용이며 법적 효력이 없습니다</p>
        </ThreadSection>
      ),
    });
  }
  if (hasDiff || raw.length > 0) {
    // AI 해설이 없으면 비교표가 본문이니 펼쳐 둔다. 있으면 접어서 해설이 먼저 보이게.
    const diffOpen = !law.ai;
    sections.push({
      key: "diff",
      node: (last) => (
        <ThreadSection
          tone="law"
          label="비교"
          title="무엇이 바뀌나요?"
          sub={hasDiff ? `신구법 비교 · ${law.diff_count}곳` : "개정문 원문"}
          last={last}
        >
          <Collapsible defaultOpen={diffOpen} className="flex flex-col gap-2.5">
            <CollapsibleTrigger className="group flex h-11 items-center justify-center gap-1 rounded-full border border-border text-[14px] font-semibold hover:bg-sunken">
              <span className="group-data-[state=open]:hidden">
                {hasDiff ? `개정 전/후 비교표 펼치기` : "개정문 원문 펼치기"}
              </span>
              <span className="hidden group-data-[state=open]:inline">접기</span>
              <ChevronDown
                className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180"
                strokeWidth={2}
              />
            </CollapsibleTrigger>
            {/* 접혀 있어도 HTML 에는 싣는다 — 검색엔진이 비교 내용을 읽게 */}
            <CollapsibleContent forceMount className="flex flex-col gap-2.5 data-[state=closed]:hidden">
              {hasDiff ? (
                <DiffView
                  rows={law.diff}
                  total={law.diff_count}
                  moreHref={`/law/${law.fact.law_id}/diff${fact.is_current ? "" : `?on=${fact.effective_date}`}`}
                />
              ) : (
                <ul className="flex flex-col gap-2 rounded-[14px] border border-border p-3.5 text-[15px] leading-relaxed">
                  {raw.map((clause, i) => (
                    <li key={i}>{clause}</li>
                  ))}
                </ul>
              )}
              <p className="text-[12px] text-muted">
                {hasDiff ? "법제처 신구법 비교를 바탕으로 자동 생성" : "개정 전/후를 자동으로 맞대지 못해 개정문 원문을 그대로 보여드려요"}
              </p>
            </CollapsibleContent>
          </Collapsible>
        </ThreadSection>
      ),
    });
  }
  if (related.length > 0) {
    sections.push({
      key: "related",
      node: (last) => (
        <ThreadSection
          tone="law"
          label="관련"
          title="관련 법령"
          sub={law.related?.parents?.length ? "상위·하위 법령" : "하위 법령"}
          last={last}
        >
          {(law.related?.parents ?? []).map((r) => (
            <RelatedCard key={r.law_id} law={r} today={today} up />
          ))}
          {(law.related?.children ?? []).map((r) => (
            <RelatedCard key={r.law_id} law={r} today={today} up={false} />
          ))}
        </ThreadSection>
      ),
    });
  }
  if (law.bill_count > 0) {
    sections.push({
      key: "bills",
      node: (last) => (
        <ThreadSection tone="law" label="발의" title="이 법을 고치려는 법안" sub={`국회 계류·처리 ${law.bill_count}건`} last={last}>
          <div className="flex flex-col overflow-hidden rounded-[14px] border border-border">
            {law.bills.map((b) => (
              <BillRow key={b.fact.bill_id} item={b} />
            ))}
          </div>
          {law.bill_count > law.bills.length && (
            <p className="text-[12px] text-muted">최근 {law.bills.length}건만 보여드려요</p>
          )}
        </ThreadSection>
      ),
    });
  }
  if (history.length > 0) {
    sections.push({
      key: "history",
      node: (last) => (
        <ThreadSection tone="law" label="이력" title="개정 이력" last={last}>
          <ol className="flex flex-col gap-1.5 text-[14px]">
            {history.map((h) => {
              // 지금 보고 있는 버전은 굵게, 나머지는 그 버전으로 가는 링크
              const viewing = h.effective_date === fact.effective_date;
              const row = (
                <>
                  <time dateTime={h.effective_date} className={cn("tnum", viewing && "font-bold text-text")}>
                    {formatDot(h.effective_date)}
                  </time>
                  {h.revision_type ?? "개정"}
                  {h.effective_date > today ? (
                    <span className="text-[12px] font-bold text-muted">시행 예정</span>
                  ) : (
                    h.effective_date === inForce && <span className="text-[12px] font-bold text-point">현행</span>
                  )}
                  {viewing && <span className="text-[12px] text-muted">· 보고 있는 버전</span>}
                </>
              );
              return (
                <li key={h.effective_date} className={cn("flex items-center gap-2", !viewing && "text-muted")}>
                  {viewing ? (
                    row
                  ) : (
                    <Link
                      href={lawPath({ law_id: fact.law_id, effective_date: h.effective_date, is_current: h.is_current })}
                      className="flex min-h-[32px] items-center gap-2 hover:text-text hover:underline"
                    >
                      {row}
                    </Link>
                  )}
                </li>
              );
            })}
          </ol>
        </ThreadSection>
      ),
    });
  }

  return (
    <Columns
      aside={
        <>
          <SharePanel info={share} />
          <SameDay date={fact.effective_date} exclude={fact.law_id} />
        </>
      }
    >
      <PageHeader title="법령" titleAs="p" backHref="/" />
      <ViewBeacon targetType="law" targetId={fact.law_id} />
      <JsonLd
        data={{
          "@context": "https://schema.org",
          "@type": "Legislation",
          name: fact.official_name,
          alternateName: law.ai?.easy_name,
          description: law.ai?.one_liner,
          legislationType: fact.law_type,
          legislationJurisdiction: "KR",
          legislationDate: fact.promulgation_date,
          legislationLegalForce: fact.effective_date <= today ? "InForce" : "NotInForce",
          temporalCoverage: `${fact.effective_date}/..`,
          legislationResponsible: fact.dept_name?.split(",").map((name) => ({ "@type": "GovernmentOrganization", name })),
          url: `${SITE_URL}/law/${fact.law_id}`,
          sameAs: fact.source_url ?? undefined,
        }}
      />
      <JsonLd
        data={breadcrumb([
          { name: "오늘의 법", path: "/" },
          { name: `${formatFull(fact.effective_date)} 시행`, path: `/date/${fact.effective_date}` },
          { name: fact.official_name, path: `/law/${fact.law_id}` },
        ])}
      />

      <PendingSwap fallback={<DetailBodySkeleton tone="law" />}>
        <article className="flex flex-col gap-3 px-4 pt-4">
          {/* 상단 요약 — 피드 카드와 같은 색 면 카드(시행 = 파랑). 살펴볼 점은 흰 종이 상자 */}
          <div className={cn("flex flex-col rounded-[24px] border px-5 pb-5 pt-4", TONE.law.surface)}>
            <div className="flex items-center gap-2.5">
              <InitialAvatar
                text={initials(fact.dept_name)}
                size={44}
                href={deptCode ? `/dept/${deptCode}` : undefined}
                className={TONE.law.dot}
              />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-[15px] font-bold">{fact.dept_name?.split(",").join(" · ") ?? "소관부처 미상"}</span>
                <span className="text-[13px] text-muted">
                  {[fact.law_type, fact.revision_type].filter(Boolean).join(" · ")}
                </span>
              </span>
              <span className={cn("shrink-0 rounded-full px-2.5 py-1 text-[12px] font-bold", badge.cls)}>{badge.label}</span>
            </div>

            <h1 className="mt-4 text-[26px] font-extrabold leading-[1.3] tracking-[-0.035em]">{title}</h1>
            {law.ai && (
              <>
                <p className="mt-3 flex items-center gap-2 text-[12px] font-bold text-point">
                  한 줄 정리 · AI
                  <ImpactTag impact={law.ai.impact} />
                </p>
                <p className="mt-1 text-[17px] font-semibold leading-[1.55] text-text/85">{law.ai.one_liner}</p>
                {law.ai.concerns && <ConcernsPaper large className="mt-4" text={law.ai.concerns} />}
              </>
            )}
            <p className="tnum mt-4 text-[14px] text-muted">
              {law.ai && <span className="block text-[13px]">{fact.official_name}</span>}
              {fact.promulgation_date && <>공포 {formatDot(fact.promulgation_date)} → </>}시행{" "}
              <b className="font-bold text-text">{formatDot(fact.effective_date)}</b>
              {fact.expiry_date && <> · 효력 종료 {formatDot(fact.expiry_date)}</>}
            </p>
          </div>

          <DetailActions
            targetType="law"
            targetId={fact.law_id}
            likes={law.reactions.likes}
            dislikes={law.reactions.dislikes}
            share={share}
            sourceUrl={fact.source_url}
            sourceLabel="법령 원문"
          />
        </article>

        {sections.length > 0 ? (
          <div className="flex flex-col px-4 pt-3.5">
            {sections.map((s, i) => (
              <div key={s.key}>{s.node(i === sections.length - 1)}</div>
            ))}
          </div>
        ) : (
          <p className="px-4 pb-1 pt-5 text-[14px] leading-relaxed text-muted">
            {fact.revision_type === "제정"
              ? "새로 만들어진 법령이라 비교할 이전 내용이 없어요. 자세한 내용은 원문에서 확인해 주세요."
              : "바뀐 내용을 아직 정리하지 못했어요. 자세한 내용은 원문에서 확인해 주세요."}
          </p>
        )}

        <div className="flex flex-col gap-2 px-4 pb-5 pt-1">
          {(hasDiff || law.ai) && (
            <BigButton href={share.cardPath!} outline>
              <ImageIcon className="h-[18px] w-[18px]" strokeWidth={1.8} />
              카드뉴스 만들기
            </BigButton>
          )}
          {fact.source_url && (
            <BigButton href={fact.source_url} external>
              법령 원문 보기
              <ExternalLink className="h-4 w-4" strokeWidth={2} />
            </BigButton>
          )}
        </div>

      </PendingSwap>
      <div className="border-t border-border">
        <SiteFooter source="law" />
      </div>
    </Columns>
  );
}

function BillRow({ item }: { item: BillItem }) {
  const { fact, lead } = item;
  const who = lead ? `${lead.name} 의원${lead.count > 1 ? ` 외 ${lead.count - 1}인` : ""}` : fact.proposer ?? "발의자 미상";
  return (
    <Link
      href={`/bill/${fact.bill_id}`}
      className="flex flex-col gap-0.5 border-b border-border px-3.5 py-3 last:border-b-0 hover:bg-sunken/60"
    >
      <span className="flex min-w-0 items-center gap-1.5 text-[13px] text-muted">
        <b className="truncate font-bold text-text">{who}</b>
        <span className="shrink-0">· {formatDot(fact.propose_date)}</span>
        <span className="ml-auto shrink-0">{billStatusView(fact.status).label}</span>
      </span>
      {lead?.party && <PartyBadge party={lead.party} />}
      <span className="line-clamp-2 text-[15px] font-semibold">
        {item.ai?.one_liner ?? item.reason_preview ?? fact.official_name}
      </span>
    </Link>
  );
}

function RelatedCard({ law, today, up }: { law: RelatedLaw; today: string; up: boolean }) {
  const when = law.effective_date
    ? law.effective_date === today
      ? "오늘 시행"
      : `${formatSlash(law.effective_date)} ${law.effective_date > today ? "시행 예정" : "시행"}`
    : null;
  return (
    <Link href={`/law/${law.law_id}`} className="flex flex-col gap-0.5 rounded-[14px] border border-border px-3.5 py-3 hover:bg-sunken/60">
      <span className="text-[13px] text-muted">
        <b className="font-bold text-text">{up ? "상위 법령" : "하위 법령"}</b>
        {[law.law_type, when].filter(Boolean).map((t) => ` · ${t}`)}
      </span>
      <span className="text-[15px] font-semibold">{law.name}</span>
    </Link>
  );
}
