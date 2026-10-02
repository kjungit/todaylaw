import { ChevronDown, CornerDownRight, Sparkles } from "lucide-react";
import Link from "next/link";

import { InitialAvatar } from "@/components/feed/Avatar";
import { ChangePreview } from "@/components/feed/ChangePreview";
import { PostActions } from "@/components/feed/PostActions";
import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { hashColor, initials, shortDept } from "@/lib/avatar";
import { formatShort, lawStatusView } from "@/lib/format";
import type { LawItem } from "@/lib/types";
import { cn } from "@/lib/utils";

const TONE: Record<string, string> = {
  effective: "text-effective",
  upcoming: "text-upcoming",
  discarded: "text-discarded",
  proposed: "text-proposed",
  neutral: "text-muted",
};

/**
 * 시행 게시물 — 피드의 기본 단위.
 *
 * 작성자 자리에 소관부처, 본문에 "무엇이 바뀌나"(비교표 발췌), 아래에 액션.
 * 같은 날 시행되는 하위법령은 스레드 답글처럼 접어 둔다.
 */
export function LawPost({
  item,
  children = [],
  compact = false,
}: {
  item: LawItem;
  children?: LawItem[];
  compact?: boolean;
}) {
  const { fact } = item;
  const status = lawStatusView(fact.effective_date, fact.revision_type);
  const href = `/law/${fact.law_id}`;
  const title = item.ai?.easy_name ?? fact.official_name;
  const color = hashColor(fact.dept_name);

  return (
    <article className="relative border-b border-border px-4 py-4 transition-colors hover:bg-sunken/40">
      <div className="flex gap-3">
        <div className="flex flex-col items-center">
          <InitialAvatar text={initials(fact.dept_name)} color={color} />
          {children.length > 0 && <div className="mt-2 w-px flex-1 bg-border" aria-hidden />}
        </div>

        <div className="min-w-0 flex-1">
          <header className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-caption">
            <span className="font-bold text-text">{shortDept(fact.dept_name)}</span>
            <span className="text-muted">·</span>
            <span className={cn("font-semibold", TONE[status.tone])}>{status.label}</span>
            {status.tone !== "effective" && (
              <time className="tnum text-muted" dateTime={fact.effective_date}>
                {formatShort(fact.effective_date)}
              </time>
            )}
            <span className="ml-auto flex gap-1">
              {fact.law_type && (
                <Badge variant="secondary" className="rounded-md px-1.5 py-0 text-[11px] font-medium">
                  {fact.law_type}
                </Badge>
              )}
              {fact.revision_type && fact.revision_type !== "일부개정" && (
                <Badge variant="outline" className="rounded-md px-1.5 py-0 text-[11px] font-medium">
                  {fact.revision_type}
                </Badge>
              )}
            </span>
          </header>

          <h3 className={cn("mt-1 font-bold leading-snug", compact ? "text-body-lg" : "text-[1.0625rem]")}>
            <Link href={href} className="after:absolute after:inset-0 hover:underline">
              {title}
            </Link>
          </h3>
          {item.ai && <p className="mt-0.5 text-caption text-muted">{fact.official_name}</p>}

          {item.ai?.one_liner && (
            <p className="mt-1.5 flex gap-1.5 text-body">
              <Sparkles className="mt-1 h-3.5 w-3.5 shrink-0 text-brand" aria-label="AI 요약" />
              {item.ai.one_liner}
            </p>
          )}

          {!compact && item.change && <ChangePreview change={item.change} />}

          {item.parent && (
            <p className="mt-2 text-caption text-muted">
              「{item.parent.name}」
              {item.parent.effective_date && ` (${formatShort(item.parent.effective_date)} 시행)`}의 세부
              규정
            </p>
          )}

          {!compact && (
            <div className="relative z-10 mt-2">
              <PostActions
                targetType="law"
                targetId={fact.law_id}
                likes={item.reactions.likes}
                dislikes={item.reactions.dislikes}
                sharePath={href}
                shareTitle={title}
              />
            </div>
          )}
        </div>
      </div>

      {children.length > 0 && (
        <Collapsible className="relative z-10 pl-[3.25rem]">
          <CollapsibleTrigger className="group flex min-h-[36px] items-center gap-1.5 text-caption font-semibold text-point hover:underline">
            <CornerDownRight className="h-4 w-4" aria-hidden />
            {threadLabel(children)}
            <ChevronDown className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180" />
          </CollapsibleTrigger>
          <CollapsibleContent className="mt-1 space-y-1">
            {children.map((child) => (
              <Link
                key={child.fact.law_id}
                href={`/law/${child.fact.law_id}`}
                className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-body hover:bg-sunken"
              >
                <Badge variant="secondary" className="rounded-md px-1.5 py-0 text-[11px]">
                  {child.fact.law_type}
                </Badge>
                <span className="min-w-0 truncate">{child.fact.official_name}</span>
                {child.change && (
                  <span className="tnum ml-auto shrink-0 text-micro text-muted">
                    {child.change.count}곳
                  </span>
                )}
              </Link>
            ))}
          </CollapsibleContent>
        </Collapsible>
      )}
    </article>
  );
}

function threadLabel(children: LawItem[]): string {
  const kinds = new Set(
    children.map((c) => (c.fact.official_name.endsWith("시행령") ? "시행령" : "시행규칙")),
  );
  return `${[...kinds].join("·")} ${children.length}건 함께 시행`;
}
