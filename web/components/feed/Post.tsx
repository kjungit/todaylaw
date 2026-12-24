import { ChevronDown, Layers } from "lucide-react";
import Link from "next/link";

import { InitialAvatar } from "@/components/feed/Avatar";
import { ChangePreview } from "@/components/feed/ChangePreview";
import { PostActions } from "@/components/feed/PostActions";
import { ImpactTag } from "@/components/ImpactTag";
import { NoticeChip } from "@/components/Notice";
import { PartyBadge } from "@/components/PartyBadge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { VoteBar } from "@/components/VoteSection";
import { initials, shortDept } from "@/lib/avatar";
import { billStatusView, lawWhen } from "@/lib/format";
import { billShare, lawPath, lawShare } from "@/lib/share-paths";
import type { BillItem, LawBundle, LawItem } from "@/lib/types";

/**
 * 피드 게시물 골격 (Post 보드) — 카드 보기(SummaryCard)와 같은 색 규칙: 시행은 파랑, 발의는 초록.
 *   [색 아바타 40]  작성자 · [시행/발의 · 단계] · 언제
 *                [정당 칩] (의원 발의만)
 *                쉬운 제목 16/700
 *                요약 15
 *                [정식명칭 칩]
 *                좋아요 · 싫어요 · 상세 · 공유
 */
const TONE = {
  law: { row: "hover:bg-point/[0.04]", avatar: "bg-point/10 text-point", label: "text-point" },
  bill: { row: "hover:bg-proposed/[0.04]", avatar: "bg-proposed/10 text-proposed", label: "text-proposed" },
} as const;
type Tone = keyof typeof TONE;

/** 시행·발의 구분 라벨 — 메타 줄 안에서 종류색 굵게 */
function Kind({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return <b className={`font-bold ${TONE[tone].label}`}>{children}</b>;
}

/** 살펴볼 점 — 카드 보기의 흰 종이 상자를 흰 바탕 리스트에서는 옅은 붉은 면으로 */
function Concerns({ text }: { text: string }) {
  return (
    <span className="mt-1 flex flex-col gap-0.5 rounded-xl bg-red-50 px-3 py-2.5 dark:bg-red-500/10">
      <span className="text-[12px] font-bold text-red-600 dark:text-red-400">살펴볼 점</span>
      <span className="text-[14px] font-semibold leading-[1.5]">{text}</span>
    </span>
  );
}

function PostShell({
  tone,
  avatar,
  meta,
  badge,
  href,
  title,
  body,
  chip,
  actions,
  after,
}: {
  tone: Tone;
  avatar: React.ReactNode;
  meta: React.ReactNode;
  badge?: React.ReactNode;
  href: string;
  title: string;
  body?: React.ReactNode;
  chip?: string | null;
  actions?: React.ReactNode;
  after?: React.ReactNode;
}) {
  return (
    // 줄 전체가 상세로 가는 링크(아래 Link 의 after 오버레이). 아바타 · 액션 · 접힌 하위법령은 z-10 으로 위에 올려 각자 동작
    <article className={`relative border-b border-border px-4 pb-2.5 pt-3.5 transition-colors ${TONE[tone].row}`}>
      <div className="flex gap-3">
        {avatar}
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex min-w-0 items-center gap-1 text-[14px]">{meta}</div>
          {badge}
          <Link href={href} className="group flex flex-col gap-1 after:absolute after:inset-0 after:content-['']">
            <span className="text-[17px] font-bold leading-[1.4] tracking-[-0.02em] group-hover:underline">
              {title}
            </span>
            {body}
          </Link>
          {chip && (
            <span className="mt-1 self-start rounded-lg border border-border px-2 py-1 text-[12px] text-muted">
              {chip}
            </span>
          )}
          {actions && <div className="relative z-10">{actions}</div>}
        </div>
      </div>
      {after && <div className="relative z-10">{after}</div>}
    </article>
  );
}

function Meta({ who, rest, impact }: { who: string; rest: React.ReactNode; impact?: string | null }) {
  return (
    <>
      <span className="truncate font-bold">{who}</span>
      <span className="shrink-0 whitespace-nowrap text-muted">· {rest}</span>
      {impact && (
        <span className="ml-1 shrink-0">
          <ImpactTag impact={impact} />
        </span>
      )}
    </>
  );
}

/** 시행 게시물. 같은 날 시행되는 하위법령은 답글처럼 접어 둔다. */
export function LawPost({
  item,
  children = [],
  today,
  linkDept = false,
}: {
  item: LawItem;
  children?: LawItem[];
  today?: string;
  linkDept?: boolean;
}) {
  const { fact } = item;
  const href = lawPath(fact);
  const title = item.ai?.easy_name ?? fact.official_name;
  const deptCode = fact.dept_code?.split(",")[0];
  const kind = [fact.law_type, lawWhen(fact.effective_date, today)].filter(Boolean).join(" · ");

  return (
    <PostShell
      tone="law"
      avatar={
        <InitialAvatar
          text={initials(fact.dept_name)}
          href={linkDept && deptCode ? `/dept/${deptCode}` : undefined}
          className={TONE.law.avatar}
        />
      }
      meta={
        <Meta
          who={shortDept(fact.dept_name)}
          rest={
            <>
              <Kind tone="law">시행</Kind> · {kind}
            </>
          }
          impact={item.ai?.impact}
        />
      }
      href={href}
      title={title}
      body={
        item.ai ? (
          <span className="flex flex-col gap-1.5">
            <span className="text-[15px] leading-[1.55]">{item.ai.one_liner}</span>
            {item.ai.concerns && <Concerns text={item.ai.concerns} />}
          </span>
        ) : item.change ? (
          <ChangePreview change={item.change} />
        ) : item.parent ? (
          <span className="text-[14px] text-muted">「{item.parent.name}」의 세부 규정</span>
        ) : null
      }
      chip={item.ai ? fact.official_name : fact.revision_type && fact.revision_type !== "일부개정" ? fact.revision_type : null}
      actions={
        <PostActions
          targetType="law"
          targetId={fact.law_id}
          likes={item.reactions.likes}
          dislikes={item.reactions.dislikes}
          href={href}
          share={lawShare(item)}
        />
      }
      after={children.length > 0 && <Thread items={children} />}
    />
  );
}

export function Thread({ items }: { items: LawItem[] }) {
  const kinds = new Set(items.map((c) => (c.fact.official_name.endsWith("시행령") ? "시행령" : "시행규칙")));
  return (
    <Collapsible className="-mx-4 mt-1 border-t border-border">
      <CollapsibleTrigger className="group flex min-h-[48px] w-full items-center gap-3 px-4 text-[14px] font-semibold text-point hover:bg-sunken/60">
        <span className="flex w-10 justify-center">
          <ChevronDown className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180" strokeWidth={2} />
        </span>
        {[...kinds].join("·")} {items.length}건 함께 시행
      </CollapsibleTrigger>
      <CollapsibleContent className="pb-2 pl-[68px] pr-4">
        {items.map((child) => (
          <Link
            key={child.fact.law_id}
            href={lawPath(child.fact)}
            className="flex items-center gap-2 rounded-lg px-2 py-2 text-[14px] hover:bg-sunken"
          >
            <span className="shrink-0 text-[12px] text-muted">{child.fact.law_type}</span>
            <span className="min-w-0 truncate">{child.fact.official_name}</span>
            {child.change && <span className="tnum ml-auto shrink-0 text-[12px] text-muted">{child.change.count}곳</span>}
          </Link>
        ))}
      </CollapsibleContent>
    </Collapsible>
  );
}

/** 발의 게시물 — 작성자 자리에 대표발의자. 정부·위원장 제출은 목록 표기로. */
export function BillPost({ item, showNotice = true }: { item: BillItem; showNotice?: boolean }) {
  const { fact, lead } = item;
  const href = `/bill/${fact.bill_id}`;
  const title = item.ai?.easy_name ?? fact.official_name;
  const who = lead ? `${lead.name} 의원${lead.count > 1 ? ` 외 ${lead.count - 1}인` : ""}` : fact.proposer ?? "발의자 미상";
  const stage = billStatusView(fact.status).label;

  return (
    <PostShell
      tone="bill"
      avatar={
        <span className="h-10 shrink-0 self-start">
          <InitialAvatar text={lead ? lead.name.slice(0, 1) : who.slice(0, 2)} className={TONE.bill.avatar} />
        </span>
      }
      meta={<Meta who={who} rest={<Kind tone="bill">발의 · {stage}</Kind>} impact={item.ai?.impact} />}
      badge={lead?.party && <PartyBadge party={lead.party} />}
      href={href}
      title={title}
      body={
        ((item.ai?.one_liner ?? item.reason_preview) || item.tally || (showNotice && fact.notice_end_date)) && (
          <span className="flex flex-col gap-1.5">
            {(item.ai?.one_liner ?? item.reason_preview) && (
              <span className="line-clamp-3 text-[15px] leading-[1.55]">{item.ai?.one_liner ?? item.reason_preview}</span>
            )}
            {item.ai?.concerns && <Concerns text={item.ai.concerns} />}
            {showNotice && <NoticeChip end={fact.notice_end_date} />}
            {item.tally && <VoteBar tally={item.tally} compact />}
          </span>
        )
      }
      chip={[item.ai ? fact.official_name : null, fact.committee].filter(Boolean).join(" · ") || null}
      actions={
        <PostActions
          targetType="bill"
          targetId={fact.bill_id}
          likes={item.reactions.likes}
          dislikes={item.reactions.dislikes}
          href={href}
          share={billShare(item)}
        />
      }
    />
  );
}

const BUNDLE_NOTE: Record<string, string> = {
  other_amendment: "다른 법이 바뀌면서 이름·인용 조문을 함께 맞춘 개정이에요. 내용이 실질적으로 바뀌는 경우는 드물어요.",
  organization: "정부 조직·정원을 정한 직제 규정의 개정이에요.",
};

/** 정비성 개정 묶음 — 하루 수백 건이 몰리는 날 피드가 묻히지 않게 게시물 하나로. */
export function BundlePost({ bundle }: { bundle: LawBundle }) {
  return (
    <article className="border-b border-border px-4 pb-2.5 pt-3.5">
      <div className="flex gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-avatar">
          <Layers className="h-[18px] w-[18px]" strokeWidth={1.8} aria-hidden />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="text-[14px]">
            <span className="font-bold">묶음</span> <span className="text-muted">· {bundle.count}건</span>
          </div>
          <p className="text-[16px] font-bold leading-[1.4] tracking-[-0.01em]">{bundle.title}</p>
          <p className="text-[15px] leading-[1.55] text-muted">{BUNDLE_NOTE[bundle.kind]}</p>
          <Collapsible>
            <CollapsibleTrigger className="group flex min-h-[40px] items-center gap-1 text-[14px] font-semibold text-point">
              전체 목록 보기
              <ChevronDown className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180" strokeWidth={2} />
            </CollapsibleTrigger>
            <CollapsibleContent>
              <ul className="mb-2 max-h-96 overflow-y-auto rounded-[14px] border border-border p-1.5">
                {bundle.items.map((item) => (
                  <li key={item.fact.law_id}>
                    <Link
                      href={lawPath(item.fact)}
                      className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-[14px] hover:bg-sunken"
                    >
                      <span className="shrink-0 text-[12px] text-muted">{item.fact.law_type}</span>
                      <span className="min-w-0 truncate">{item.fact.official_name}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </CollapsibleContent>
          </Collapsible>
        </div>
      </div>
    </article>
  );
}

/** 촘촘한 줄 (캘린더 목록) — 아바타 36 · 메타 · 제목 · 한 줄 요약. */
export function CompactRow({ item, today }: { item: LawItem; today?: string }) {
  const { fact } = item;
  const status = lawWhen(fact.effective_date, today).replace(/^\d+\/\d+ /, "");
  return (
    <Link
      href={lawPath(fact)}
      className="flex gap-3 border-b border-border px-4 py-3 hover:bg-sunken/60"
    >
      <InitialAvatar text={initials(fact.dept_name)} size={36} />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-[13px] text-muted">
          <b className="font-bold text-text">{shortDept(fact.dept_name)}</b> · {fact.law_type ?? "법령"} · {status}
        </span>
        <span className="text-[15px] font-bold leading-snug">{item.ai?.easy_name ?? fact.official_name}</span>
        {item.ai?.one_liner && <span className="truncate text-[14px] text-muted">{item.ai.one_liner}</span>}
      </span>
    </Link>
  );
}
