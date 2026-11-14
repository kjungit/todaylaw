import Link from "next/link";

import { Thread } from "@/components/feed/Post";
import { PostActions } from "@/components/feed/PostActions";
import { ConcernsLine } from "@/components/ConcernsLine";
import { ImpactTag } from "@/components/ImpactTag";
import { formatMonthDay, todayIso } from "@/lib/format";
import { billShare, lawPath, lawShare } from "@/lib/share-paths";
import type { BillItem, LawItem } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * 피드 카드 보기 — 공유용 "요약 1장"(lib/cards.tsx Summary) 과 같은 구성을 화면용으로.
 *   [배지]  N월 N일부터 시행
 *   쉬운 제목 22/700
 *   정식명칭 · 소관
 *   [한 줄 정리 · AI]  (포인트색 옅은 바탕)
 *   [개정 전 | 개정 후]  (둘 다 48자 이하일 때만)
 *   출처 · AI 참고 안내
 *   좋아요 · 싫어요 · 상세 · 공유
 * 이미지를 받아오지 않고 HTML 로 그린다 — 가볍고, 글자를 고를 수 있고, 다크모드를 따른다.
 */

const MAX_CHANGE = 48;

function Pill({ outline = false, children }: { outline?: boolean; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        "self-start rounded-full px-3 py-1 text-[13px] font-bold",
        outline ? "border-2 border-point text-point" : "bg-point text-on-point",
      )}
    >
      {children}
    </span>
  );
}

function OneLiner({ text, impact, concerns }: { text: string; impact?: string | null; concerns?: string | null }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-2xl bg-point/10 px-4 py-3.5">
      <span className="flex items-center gap-2 text-[12px] font-bold text-point">
        한 줄 정리 · AI
        <ImpactTag impact={impact} />
      </span>
      <p className="line-clamp-5 text-[17px] font-bold leading-[1.45] tracking-[-0.02em] text-point">{text}</p>
      {concerns && (
        <div className="mt-1 border-t border-point/20 pt-2">
          <ConcernsLine text={concerns} />
        </div>
      )}
    </div>
  );
}

function BeforeAfter({ before, after }: { before: string; after: string }) {
  return (
    <div className="grid grid-cols-2 gap-2.5">
      <div className="flex flex-col gap-1 rounded-2xl border border-border px-3.5 py-3">
        <span className="text-[12px] font-semibold text-muted">개정 전</span>
        <p className="line-clamp-3 text-[14px] font-semibold leading-[1.35] text-muted line-through">{before}</p>
      </div>
      <div className="flex flex-col gap-1 rounded-2xl border-2 border-point px-3.5 py-3">
        <span className="text-[12px] font-bold text-point">개정 후</span>
        <p className="line-clamp-3 text-[14px] font-bold leading-[1.35]">{after}</p>
      </div>
    </div>
  );
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="line-clamp-1 self-start rounded-xl border border-border px-3 py-1.5 text-[13px] text-muted">
      {children}
    </span>
  );
}

function CardFrame({
  href,
  source,
  actions,
  after,
  children,
}: {
  href: string;
  source: string;
  actions: React.ReactNode;
  after?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    // 1열(모바일)은 줄 구분선, 격자(md+)에서는 칸 자체가 구분이라 선을 뺀다. 높이를 맞춰 액션 줄이 바닥에 깔린다.
    <article className="flex flex-col border-b border-border px-4 pb-4 pt-4 md:border-b-0 md:px-0 md:pt-0">
      {/* 액션 줄(좋아요·상세·공유)도 카드 안에 — 밖에 두면 어느 카드의 것인지 흐려진다 */}
      <div className="flex flex-1 flex-col gap-4 rounded-[20px] border border-border px-5 pb-2 pt-5">
        <Link href={href} className="group flex flex-1 flex-col gap-4">
          {children}
        </Link>
        <div className="border-t border-border pt-2.5">
          <p className="text-[12px] leading-relaxed text-muted">{source} · AI 해설은 참고용이며 법적 효력이 없습니다</p>
          {actions}
        </div>
      </div>
      {after}
    </article>
  );
}

/** 시행 법령 카드. 같은 날 시행되는 하위법령은 리스트 보기와 같이 접어 둔다. */
export function LawCard({
  item,
  children = [],
  today = todayIso(),
}: {
  item: LawItem;
  children?: LawItem[];
  today?: string;
}) {
  const { fact } = item;
  const href = lawPath(fact);
  const title = item.ai?.easy_name ?? fact.official_name;
  const badge = fact.effective_date === today ? "오늘부터 시행" : `${formatMonthDay(fact.effective_date)}부터 시행`;
  const meta = [item.ai ? fact.official_name : null, fact.dept_name?.split(",").join(", ")].filter(Boolean).join(" · ");
  const preview = item.change?.source !== "raw" ? item.change?.preview : null;
  const hasChange = !!(
    preview?.before &&
    preview.after &&
    preview.before.length <= MAX_CHANGE &&
    preview.after.length <= MAX_CHANGE
  );

  return (
    <CardFrame
      href={href}
      source="출처: 국가법령정보센터"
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
    >
      <Pill>{badge}</Pill>
      <div className="flex flex-col gap-1.5">
        <h3 className="line-clamp-3 text-[22px] font-bold leading-[1.25] tracking-[-0.03em] group-hover:underline">
          {title}
        </h3>
        {meta && <p className="truncate text-[14px] text-muted">{meta}</p>}
      </div>
      {item.ai?.one_liner && <OneLiner text={item.ai.one_liner} impact={item.ai.impact} concerns={item.ai.concerns} />}
      {hasChange && <BeforeAfter before={preview!.before!} after={preview!.after!} />}
      {!item.ai?.one_liner && !hasChange && <Chip>{fact.official_name}</Chip>}
    </CardFrame>
  );
}

/** 발의 법안 카드 — 배지는 테두리형, 메타는 대표발의자 · 소관위. */
export function BillCard({ item }: { item: BillItem }) {
  const { fact, lead } = item;
  const href = `/bill/${fact.bill_id}`;
  const title = item.ai?.easy_name ?? fact.official_name;
  const who = lead ? `${lead.name} 의원${lead.count > 1 ? ` 외 ${lead.count - 1}인` : ""}` : fact.proposer ?? "발의자 미상";
  const summary = item.ai?.one_liner ?? item.reason_preview ?? null;

  return (
    <CardFrame
      href={href}
      source="출처: 열린국회정보"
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
    >
      <Pill outline>{formatMonthDay(fact.propose_date)} 발의</Pill>
      <div className="flex flex-col gap-1.5">
        <h3 className="line-clamp-3 text-[22px] font-bold leading-[1.25] tracking-[-0.03em] group-hover:underline">
          {title}
        </h3>
        <p className="truncate text-[14px] text-muted">
          {who} · {fact.committee ?? "소관위 미정"}
        </p>
      </div>
      {summary ? <OneLiner text={summary} impact={item.ai?.impact} concerns={item.ai?.concerns} /> : <Chip>{fact.official_name}</Chip>}
    </CardFrame>
  );
}
