import { diffWordsWithSpace } from "diff";
import { Info } from "lucide-react";

import type { DiffRow } from "@/lib/types";

/**
 * 개정 전/후 비교 — 바뀐 단어만 칠한다 (삭제: 빨간 취소선, 추가: 초록 굵게).
 *
 * 좁은 피드 폭(600px)에서 좌우 2단은 한글이 너무 좁아져 **위아래로** 쌓는다.
 * 한국어는 조사가 붙어 단어 단위가 글자 단위보다 덜 산만하다.
 * 거의 전부 바뀐 행은 칠해도 의미가 없어 원문 그대로 보여준다.
 */
export function DiffView({ rows }: { rows: DiffRow[] }) {
  if (rows.length === 0) return null;
  return (
    <section className="border-b border-border px-4 py-5">
      <h2 className="text-title font-extrabold">무엇이 바뀌나요?</h2>
      <p className="mt-1 flex gap-1.5 text-micro text-muted">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
        법제처 신구법 비교에서 가져온 원문입니다(AI 아님). 법제처가 자동 생성한 참고용 자료이므로
        정확한 내용은 법령 원문을 확인해 주세요.
      </p>
      <ol className="mt-4 space-y-3">
        {rows.map((row, i) => (
          <li key={`${row.article_label}-${i}`} className="overflow-hidden rounded-2xl border border-border">
            <p className="flex items-center gap-2 border-b border-border bg-sunken/70 px-4 py-2 text-caption font-semibold">
              {row.article_label}
              {row.article_title && <span className="font-normal text-muted">{row.article_title}</span>}
              <span className="ml-auto text-micro font-medium text-muted">
                {row.before == null ? "신설" : row.after == null ? "삭제" : "개정"}
              </span>
            </p>
            <Pair before={row.before} after={row.after} />
          </li>
        ))}
      </ol>
    </section>
  );
}

function Pair({ before, after }: { before: string | null; after: string | null }) {
  if (before == null || after == null) {
    return (
      <div className="px-4 py-3 text-body">
        {before == null ? (
          <p className="diff-ins inline">{after}</p>
        ) : (
          <p className="diff-del inline">{before}</p>
        )}
      </div>
    );
  }

  const parts = diffWordsWithSpace(before, after);
  const changed = parts.filter((p) => p.added || p.removed).reduce((n, p) => n + p.value.length, 0);
  // 절반 넘게 바뀌면 단어별로 칠해도 읽기만 어려워진다 — 원문 그대로 + '전면 개정' 표시.
  const heavy = changed > (before.length + after.length) * 0.45;

  return (
    <div className="divide-y divide-border text-body">
      <div className="px-4 py-3">
        <p className="text-micro font-semibold text-muted">개정 전</p>
        <p className="mt-1 text-text/80">
          {heavy
            ? before
            : parts
                .filter((p) => !p.added)
                .map((p, i) =>
                  p.removed ? (
                    <del key={i} className="diff-del">
                      {p.value}
                    </del>
                  ) : (
                    <span key={i}>{p.value}</span>
                  ),
                )}
        </p>
      </div>
      <div className="px-4 py-3">
        <p className="text-micro font-semibold text-muted">
          개정 후{heavy && <span className="ml-1.5 font-medium text-upcoming">· 문장 전체가 바뀜</span>}
        </p>
        <p className="mt-1">
          {heavy
            ? after
            : parts
                .filter((p) => !p.removed)
                .map((p, i) =>
                  p.added ? (
                    <ins key={i} className="diff-ins no-underline">
                      {p.value}
                    </ins>
                  ) : (
                    <span key={i}>{p.value}</span>
                  ),
                )}
        </p>
      </div>
    </div>
  );
}
