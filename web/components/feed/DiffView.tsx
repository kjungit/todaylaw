import { ChevronDown, ChevronRight } from "lucide-react";
import Link from "next/link";

import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { wordDiff } from "@/lib/word-diff";
import type { DiffRow } from "@/lib/types";

/**
 * 개정 전/후 비교 (LawFeed '무엇이 바뀌나요?').
 *   개정 전 : 흐린 글씨, 지워진 단어 취소선
 *   개정 후 : 포인트색 옅은 바탕, 새로 들어간 단어 굵게
 * 위아래로 쌓는다 — 좁은 폭에서 좌우 2단은 한글이 너무 좁아진다.
 * 절반 넘게 바뀐 행은 단어별로 칠해도 읽기만 어려워 원문 그대로 둔다.
 */
const PREVIEW = 3;
/**
 * 상세 화면에 싣는 비교표 행 수. 넘으면 전체 비교표 화면(`/law/[id]/diff`)으로 보낸다.
 * 접어 둔 행도 펼칠 때를 위해 RSC 데이터로 통째로 실려서, 30행이면 상세가 250KB 였다.
 */
export const DIFF_INLINE = 10;

export function DiffView({ rows, total, moreHref }: { rows: DiffRow[]; total: number; moreHref: string }) {
  const head = rows.slice(0, PREVIEW);
  const rest = rows.slice(PREVIEW);
  return (
    <div className="flex flex-col gap-3">
      <ol className="flex flex-col gap-3">{head.map(renderRow)}</ol>
      {rest.length > 0 && (
        // 조문이 수십 곳 바뀌는 법도 있다 — 나머지는 접어서 해설·관련 법령이 묻히지 않게
        <Collapsible className="flex flex-col gap-3">
          <CollapsibleContent>
            <ol className="flex flex-col gap-3">{rest.map(renderRow)}</ol>
          </CollapsibleContent>
          <CollapsibleTrigger className="group flex h-11 items-center justify-center gap-1 rounded-full border border-border text-[14px] font-semibold hover:bg-sunken">
            <span className="group-data-[state=open]:hidden">나머지 {rest.length}곳 더 보기</span>
            <span className="hidden group-data-[state=open]:inline">접기</span>
            <ChevronDown className="h-4 w-4 transition-transform group-data-[state=open]:rotate-180" />
          </CollapsibleTrigger>
        </Collapsible>
      )}
      {total > rows.length && (
        // 수백 곳이 바뀌는 개정은 상세에 다 실으면 화면이 MB 단위가 된다 — 전체는 따로
        <Link
          href={moreHref}
          className="flex h-11 items-center justify-center gap-1 rounded-full border border-border text-[14px] font-semibold text-point hover:bg-sunken"
        >
          비교표 전체 {total}곳 보기
          <ChevronRight className="h-4 w-4" strokeWidth={2} />
        </Link>
      )}
    </div>
  );
}

/** 전체 비교표 화면용 — 접지 않고 그대로. `start` 는 쪽 첫 행의 번호(키 중복 방지). */
export function DiffList({ rows, start = 0 }: { rows: DiffRow[]; start?: number }) {
  return <ol className="flex flex-col gap-3">{rows.map((row, i) => renderRow(row, start + i))}</ol>;
}

function renderRow(row: DiffRow, i: number) {
  return (
    <li key={`${row.article_label}-${i}`} className="overflow-hidden rounded-[14px] border border-border">
      <p className="flex items-center gap-2 border-b border-border px-3.5 py-2 text-[13px] font-semibold">
        <span className="shrink-0 whitespace-nowrap">{row.article_label}</span>
        {row.article_title && <span className="min-w-0 truncate font-normal text-muted">{row.article_title}</span>}
        <span className="ml-auto shrink-0 whitespace-nowrap text-[12px] font-medium text-muted">
          {row.before == null ? "신설" : row.after == null ? "삭제" : "개정"}
        </span>
      </p>
      <Pair before={row.before} after={row.after} />
    </li>
  );
}

function Pair({ before, after }: { before: string | null; after: string | null }) {
  const parts = before != null && after != null ? wordDiff(before, after) : null;
  const changed = parts?.filter((p) => p.added || p.removed).reduce((n, p) => n + p.value.length, 0) ?? 0;
  const heavy = !!parts && changed > ((before?.length ?? 0) + (after?.length ?? 0)) * 0.45;
  const plain = !parts || heavy;

  return (
    <>
      {before != null && (
        <div className="border-b border-border px-3.5 py-3">
          <p className="text-[12px] font-semibold text-muted">개정 전</p>
          <p className="mt-1 text-[15px] leading-relaxed text-muted">
            {plain ? (
              <span className={after == null ? "line-through" : undefined}>{before}</span>
            ) : (
              parts!
                .filter((p) => !p.added)
                .map((p, i) => (p.removed ? <del key={i}>{p.value}</del> : p.value))
            )}
          </p>
        </div>
      )}
      <div className="bg-point/[.07] px-3.5 py-3">
        <p className="text-[12px] font-bold text-point">
          개정 후{heavy && <span className="ml-1.5 font-medium text-muted">· 문장 전체가 바뀜</span>}
        </p>
        <p className="mt-1 text-[15px] leading-relaxed">
          {after == null ? (
            <span className="text-muted">삭제</span>
          ) : plain ? (
            after
          ) : (
            parts!
              .filter((p) => !p.removed)
              .map((p, i) =>
                p.added ? (
                  <strong key={i} className="font-bold">
                    {p.value}
                  </strong>
                ) : (
                  p.value
                ),
              )
          )}
        </p>
      </div>
    </>
  );
}
