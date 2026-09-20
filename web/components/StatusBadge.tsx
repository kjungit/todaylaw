import type { StatusTone, StatusView } from "@/lib/format";

const TONE_COLOR: Record<StatusTone, string> = {
  proposed: "text-proposed",
  effective: "text-effective",
  upcoming: "text-upcoming",
  discarded: "text-discarded",
  neutral: "text-muted",
};

const TONE_DOT: Record<StatusTone, string> = {
  proposed: "bg-proposed",
  effective: "bg-effective",
  upcoming: "bg-upcoming",
  discarded: "bg-discarded",
  neutral: "bg-muted",
};

/**
 * 상태 뱃지.
 *
 * 색으로만 구분하지 않는다 — 점 + **텍스트 라벨을 항상 병기**한다 (색각 이상 대응).
 */
export function StatusBadge({ status }: { status: StatusView }) {
  return (
    <span className={`inline-flex items-center gap-1.5 text-micro ${TONE_COLOR[status.tone]}`}>
      <span
        aria-hidden
        className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${TONE_DOT[status.tone]}`}
      />
      {status.label}
    </span>
  );
}
