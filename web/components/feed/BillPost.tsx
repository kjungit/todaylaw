import Link from "next/link";

import { InitialAvatar } from "@/components/feed/Avatar";
import { PostActions } from "@/components/feed/PostActions";
import { Badge } from "@/components/ui/badge";
import { billStatusView, formatShort } from "@/lib/format";
import { partyColor } from "@/lib/party";
import type { BillItem } from "@/lib/types";
import { cn } from "@/lib/utils";

const TONE: Record<string, string> = {
  effective: "text-effective",
  upcoming: "text-upcoming",
  discarded: "text-discarded",
  proposed: "text-proposed",
  neutral: "text-muted",
};

/**
 * 발의 게시물 — 작성자 자리에 대표발의자, 테두리는 정당색.
 * 정부·위원장 제출은 명단이 없으므로 목록 표기("정부", "○○위원장")로.
 */
export function BillPost({ item }: { item: BillItem }) {
  const { fact, lead } = item;
  const status = billStatusView(fact.status);
  const href = `/bill/${fact.bill_id}`;
  const title = item.ai?.easy_name ?? fact.official_name;

  const author = lead?.name ?? fact.proposer ?? "발의자 미상";
  const color = lead ? partyColor(lead.party) : "#6B6B6B";

  return (
    <article className="relative border-b border-border px-4 py-4 transition-colors hover:bg-sunken/40">
      <div className="flex gap-3">
        <InitialAvatar
          text={lead ? lead.name.slice(0, 1) : author.slice(0, 2)}
          color={color}
          ring={lead ? color : undefined}
        />
        <div className="min-w-0 flex-1">
          <header className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-caption">
            <span className="font-bold text-text">{author}</span>
            {lead?.party && (
              <span
                className="rounded px-1.5 text-[11px] font-semibold text-white"
                style={{ backgroundColor: color }}
              >
                {lead.party}
              </span>
            )}
            {lead && lead.count > 1 && <span className="text-muted">외 {lead.count - 1}인</span>}
            <span className="text-muted">·</span>
            <time className="tnum text-muted" dateTime={fact.propose_date}>
              {formatShort(fact.propose_date)} 발의
            </time>
            <span className={cn("ml-auto font-semibold", TONE[status.tone])}>{status.label}</span>
          </header>

          <h3 className="mt-1 text-[1.0625rem] font-bold leading-snug">
            <Link href={href} className="after:absolute after:inset-0 hover:underline">
              {title}
            </Link>
          </h3>

          {item.reason_preview && (
            <p className="mt-1.5 line-clamp-3 text-body text-text/85">{item.reason_preview}</p>
          )}

          <div className="mt-2 flex flex-wrap gap-1">
            {fact.committee && (
              <Badge variant="secondary" className="rounded-md px-1.5 py-0 text-[11px] font-medium">
                {fact.committee}
              </Badge>
            )}
          </div>

          <div className="relative z-10 mt-1">
            <PostActions
              targetType="bill"
              targetId={fact.bill_id}
              likes={item.reactions.likes}
              dislikes={item.reactions.dislikes}
              sharePath={href}
              shareTitle={title}
            />
          </div>
        </div>
      </div>
    </article>
  );
}
