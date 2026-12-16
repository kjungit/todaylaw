import { ChevronDown } from "lucide-react";

import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { formatDot } from "@/lib/format";
import { partyColor } from "@/lib/party";
import type { BillVoteOut, MemberVote, VoteTally } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * 본회의 표결 — 국회 전자투표 기록을 그대로 보여 준다.
 * 순위 · 점수 · 평가 문구는 붙이지 않는다. 색은 찬반을 좋고 나쁨으로 읽히지 않게 무채색 단계로만.
 */
export const VOTE_KEYS = ["yes", "no", "abstain", "absent"] as const;
type VoteKey = (typeof VOTE_KEYS)[number];

export const VOTE_LABEL: Record<VoteKey, string> = { yes: "찬성", no: "반대", abstain: "기권", absent: "불참" };
const VOTE_BAR: Record<VoteKey, string> = {
  yes: "bg-text",
  no: "bg-text/55",
  abstain: "bg-text/30",
  absent: "bg-border",
};

/** 찬성 · 반대 · 기권 · 불참 막대 + 숫자. 목록 카드에서도 쓴다(compact). */
export function VoteBar({ tally, compact = false }: { tally: VoteTally; compact?: boolean }) {
  const total = VOTE_KEYS.reduce((n, k) => n + tally[k], 0) || 1;
  return (
    <div className="flex flex-col gap-2">
      <div className={cn("flex overflow-hidden rounded-full", compact ? "h-1.5" : "h-2.5")} aria-hidden>
        {VOTE_KEYS.map((k) =>
          tally[k] > 0 ? <span key={k} className={VOTE_BAR[k]} style={{ width: `${(tally[k] / total) * 100}%` }} /> : null,
        )}
      </div>
      <div className={cn("tnum flex flex-wrap gap-x-3 gap-y-1", compact ? "text-[13px] text-muted" : "text-[14px]")}>
        {VOTE_KEYS.map((k) => (
          <span key={k} className="inline-flex items-center gap-1.5">
            <span className={cn("h-2 w-2 rounded-full", VOTE_BAR[k])} aria-hidden />
            {VOTE_LABEL[k]} <b className="font-bold">{tally[k]}</b>
          </span>
        ))}
      </div>
    </div>
  );
}

export function VoteSection({ vote }: { vote: BillVoteOut }) {
  const groups = VOTE_KEYS.map((k) => ({ key: k, members: vote.members.filter((m) => m.result === k) })).filter(
    (g) => g.members.length > 0,
  );
  return (
    <>
      <VoteBar tally={vote} />
      {vote.parties.length > 0 && (
        <div className="overflow-x-auto">
          <table className="tnum w-full min-w-[320px] text-[14px]">
            <caption className="sr-only">정당별 표결 (표결 당시 소속)</caption>
            <thead>
              <tr className="text-[12px] text-muted">
                <th scope="col" className="py-1.5 text-left font-medium">
                  정당
                </th>
                {VOTE_KEYS.map((k) => (
                  <th key={k} scope="col" className="w-12 py-1.5 text-right font-medium">
                    {VOTE_LABEL[k]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {vote.parties.map((p) => (
                <tr key={p.party} className="border-t border-border">
                  <th scope="row" className="py-1.5 text-left font-semibold">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: partyColor(p.party) }} aria-hidden />
                      {p.party}
                    </span>
                  </th>
                  {VOTE_KEYS.map((k) => (
                    <td key={k} className={cn("py-1.5 text-right", p[k] === 0 && "text-muted/60")}>
                      {p[k]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {groups.length > 0 && (
        <Collapsible>
          <CollapsibleTrigger className="group inline-flex h-9 items-center gap-1 rounded-full border border-border px-3.5 text-[13px] font-semibold hover:bg-sunken">
            의원별 표결 보기
            <ChevronDown className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180" />
          </CollapsibleTrigger>
          <CollapsibleContent className="flex flex-col gap-4 pt-3">
            {groups.map((g) => (
              <MemberGroup key={g.key} label={VOTE_LABEL[g.key]} members={g.members} />
            ))}
          </CollapsibleContent>
        </Collapsible>
      )}
      <p className="text-[12px] leading-[1.6] text-muted">
        국회 본회의 전자투표 기록 그대로예요{vote.vote_date && ` · ${formatDot(vote.vote_date)} 표결`}. 정당은 표결 당시 소속이고,
        불참은 재적 의원 중 투표하지 않은 의원이에요. 출처 열린국회정보
      </p>
    </>
  );
}

function MemberGroup({ label, members }: { label: string; members: MemberVote[] }) {
  return (
    <section className="flex flex-col gap-1.5">
      <h3 className="text-[13px] font-bold">
        {label} <span className="font-medium text-muted">{members.length}명</span>
      </h3>
      <ul className="grid grid-cols-2 gap-x-4 gap-y-1.5 sm:grid-cols-3">
        {members.map((m, i) => (
          <li key={`${m.name}-${i}`} className="flex min-w-0 items-center gap-1.5 text-[14px]" title={m.district ?? undefined}>
            <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: partyColor(m.party) }} aria-hidden />
            <span className="shrink-0">{m.name}</span>
            {m.party && <span className="truncate text-[12px] text-muted">{m.party}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
