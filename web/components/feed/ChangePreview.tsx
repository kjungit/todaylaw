import { wordDiff } from "@/lib/word-diff";
import type { ChangeInfo } from "@/lib/types";

/**
 * 피드 본문 — 비교표 첫 행에서 바뀐 구간만(원문 발췌, AI 아님).
 * 개정 전: 흐린 취소선 / 개정 후: 포인트색 옅은 바탕 + 바뀐 단어 굵게. 나머지 행은 "외 N곳".
 */
export function ChangePreview({ change }: { change: ChangeInfo }) {
  const preview = change.preview;
  if (!preview) return null;
  const rest = change.count - 1;

  if (change.source === "raw") {
    return (
      <div className="mt-1 rounded-[14px] border border-border px-3.5 py-2.5 text-[14px]">
        <p className="line-clamp-3">{preview.after}</p>
        <p className="mt-1 text-[12px] text-muted">개정문 원문 발췌{rest > 0 && ` · 외 ${rest}곳`}</p>
      </div>
    );
  }

  const parts = preview.before && preview.after ? wordDiff(preview.before, preview.after) : null;

  return (
    <div className="mt-1 overflow-hidden rounded-[14px] border border-border text-[14px] leading-relaxed">
      {preview.before != null && (
        <div className="border-b border-border px-3.5 py-2 text-muted">
          <p className="line-clamp-2">
            {parts ? (
              parts
                .filter((p) => !p.added)
                .map((p, i) => (p.removed ? <del key={i}>{p.value}</del> : <span key={i}>{p.value}</span>))
            ) : (
              <del>{preview.before}</del>
            )}
          </p>
        </div>
      )}
      <div className="bg-point/[.07] px-3.5 py-2">
        {preview.after != null ? (
          <p className="line-clamp-3">
            {parts ? (
              parts
                .filter((p) => !p.removed)
                .map((p, i) =>
                  p.added ? (
                    <strong key={i} className="font-bold text-point">
                      {p.value}
                    </strong>
                  ) : (
                    <span key={i}>{p.value}</span>
                  ),
                )
            ) : (
              <strong className="font-bold">{preview.after}</strong>
            )}
          </p>
        ) : (
          <p className="text-muted">삭제</p>
        )}
      </div>
      {rest > 0 && (
        <p className="border-t border-border px-3.5 py-1.5 text-[12px] text-muted">
          외 <span className="tnum">{rest}</span>곳 더 바뀜
        </p>
      )}
    </div>
  );
}
