import Link from "next/link";

import { AICaption } from "@/components/AIDisclaimer";
import { StatusBadge } from "@/components/StatusBadge";
import { billStatusView, formatDot, formatShort, lawStatusView } from "@/lib/format";
import { type AnyItem, displayTitle, isLawItem, itemHref } from "@/lib/types";

/**
 * 법안/법령 카드 — 서비스의 90%.
 *
 * · 큰 제목은 AI 가 만든 쉬운 이름, 정식 법령명은 하단 캡션으로 내린다.
 * · AI 요약이 없으면(`ai === null`) 정식명칭을 제목으로 쓰고 면책 문구도 붙이지 않는다.
 * · 그림자 대신 1px 보더. 목록이 길어서 그림자를 쓰면 화면이 지저분해진다.
 * · 하위법령은 모법 한 줄을 단다. 시행령만 덩그러니 보면 "이게 뭔데?"가 된다.
 */
export function ItemCard({ item }: { item: AnyItem }) {
  const law = isLawItem(item);
  const status = law
    ? lawStatusView(item.fact.effective_date, item.fact.revision_type)
    : billStatusView(item.fact.status);
  const date = law ? item.fact.effective_date : item.fact.propose_date;

  const meta = law
    ? [item.fact.official_name, item.fact.revision_type, item.fact.dept_name]
    : [item.fact.official_name, item.fact.committee];

  return (
    <article className="card p-4 transition-colors hover:border-brand/50 sm:p-5">
      <header className="flex items-baseline justify-between gap-3">
        <span className="flex items-baseline gap-2">
          <StatusBadge status={status} />
          {law && item.fact.law_type && (
            <span className="text-micro text-muted">{item.fact.law_type}</span>
          )}
        </span>
        <time className="text-micro text-muted" dateTime={date}>
          {formatDot(date)}
        </time>
      </header>

      <h3 className="mt-3 text-title">
        <Link href={itemHref(item)} className="hover:text-brand">
          {displayTitle(item)}
        </Link>
      </h3>

      {item.ai && (
        <>
          <p className="mt-1.5 text-body-lg text-text">{item.ai.one_liner}</p>
          <div className="mt-1.5">
            <AICaption />
          </div>
        </>
      )}

      <p className="mt-3 text-caption text-muted">
        {meta.filter(Boolean).join(" · ")}
      </p>
      {law && item.parent && (
        <p className="mt-1 text-caption text-muted">
          └ 「{item.parent.name}」
          {item.parent.effective_date && `(${formatShort(item.parent.effective_date)} 시행)`}의 세부
          규정
        </p>
      )}

      <footer className="mt-3 flex items-center gap-4 border-t border-border pt-3 text-caption text-muted">
        <span className="tnum" aria-label="좋아요">
          👍 {item.reactions.likes}
        </span>
        <span className="tnum" aria-label="싫어요">
          👎 {item.reactions.dislikes}
        </span>
        <Link href={itemHref(item)} className="ml-auto text-brand hover:underline">
          자세히 보기
        </Link>
      </footer>
    </article>
  );
}
