import { diffWordsWithSpace } from "diff";
import { ArrowDown } from "lucide-react";

import type { ChangeInfo } from "@/lib/types";

/**
 * 피드 본문 — 비교표 첫 행에서 바뀐 구간만. 원문 발췌라 사실 데이터다(AI 아님).
 * 바뀐 단어만 칠한다(삭제: 빨간 취소선, 추가: 초록). 나머지 행은 "외 N곳".
 */
export function ChangePreview({ change }: { change: ChangeInfo }) {
  const preview = change.preview;
  if (!preview) return null;
  const rest = change.count - 1;

  if (change.source === "raw") {
    return (
      <div className="mt-2 rounded-xl border border-border bg-sunken/60 px-3.5 py-2.5 text-body">
        <p className="line-clamp-3">{preview.after}</p>
        <p className="mt-1 text-micro text-muted">개정문 원문 발췌{rest > 0 && ` · 외 ${rest}곳`}</p>
      </div>
    );
  }

  const parts =
    preview.before && preview.after ? diffWordsWithSpace(preview.before, preview.after) : null;

  return (
    <div className="mt-2 overflow-hidden rounded-xl border border-border text-body">
      {preview.before != null && (
        <div className="bg-sunken/60 px-3.5 py-2 text-muted">
          <p className="line-clamp-2">
            {parts
              ? parts
                  .filter((p) => !p.added)
                  .map((p, i) =>
                    p.removed ? (
                      <del key={i} className="diff-del">
                        {p.value}
                      </del>
                    ) : (
                      <span key={i}>{p.value}</span>
                    ),
                  )
              : <del className="diff-del">{preview.before}</del>}
          </p>
        </div>
      )}
      {preview.before != null && preview.after != null && (
        <div className="flex justify-center bg-sunken/60">
          <ArrowDown className="-my-1 h-3.5 w-3.5 text-muted" aria-hidden />
        </div>
      )}
      <div className="px-3.5 py-2">
        {preview.after != null ? (
          <p className="line-clamp-3">
            {parts
              ? parts
                  .filter((p) => !p.removed)
                  .map((p, i) =>
                    p.added ? (
                      <ins key={i} className="diff-ins no-underline">
                        {p.value}
                      </ins>
                    ) : (
                      <span key={i}>{p.value}</span>
                    ),
                  )
              : <ins className="diff-ins no-underline">{preview.after}</ins>}
          </p>
        ) : (
          <p className="text-muted">삭제</p>
        )}
      </div>
      {rest > 0 && (
        <p className="border-t border-border px-3.5 py-1.5 text-micro text-muted">
          외 <span className="tnum">{rest}</span>곳 더 바뀜
        </p>
      )}
    </div>
  );
}
