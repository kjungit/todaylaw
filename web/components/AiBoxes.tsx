/**
 * AI 요약 상자 두 개 — 피드 카드·리스트·상세 상단 공용.
 *   OneLinerBox  파란 테두리: "한 줄 정리 · AI" 머리만 파랑, 본문은 기본 글자색(라이트 검정·다크 흰색) + 영향도
 *   ConcernsBox  붉은 테두리 + 주의 아이콘: "살펴볼 점" — 시행되면 문제가 되거나 우려될 수 있는 점
 *                1~2문장(요약 v6~, 110자 이내)
 * 둘 다 배경 없이 같은 굵기의 테두리로 나란히 놓여 색만으로 구분된다. 리스트 뷰는 compact 로 한 단계 작게.
 */
import { ImpactTag } from "@/components/ImpactTag";

export function OneLinerBox({ text, impact }: { text: string; impact?: string | null }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-2xl border-[1.5px] border-point/70 px-4 py-3.5">
      <span className="flex items-center gap-2 text-[12px] font-bold text-point">
        한 줄 정리 · AI
        <ImpactTag impact={impact} />
      </span>
      <p className="line-clamp-5 text-[17px] font-bold leading-[1.45] tracking-[-0.02em]">{text}</p>
    </div>
  );
}

export function ConcernsBox({ text, compact = false }: { text: string; compact?: boolean }) {
  return (
    <div
      className={
        compact
          ? "flex flex-col gap-1 rounded-xl border-[1.5px] border-red-500/70 px-3 py-2.5"
          : "flex flex-col gap-1.5 rounded-2xl border-[1.5px] border-red-500/70 px-4 py-3.5"
      }
    >
      <span className="flex items-center gap-1.5 text-[12px] font-bold text-red-600 dark:text-red-400">
        <svg
          aria-hidden
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
          <path d="M12 9v4" />
          <path d="M12 17h.01" />
        </svg>
        살펴볼 점
      </span>
      <p className={compact ? "text-[14px] font-medium leading-[1.5]" : "text-[15px] font-semibold leading-[1.5]"}>{text}</p>
    </div>
  );
}
