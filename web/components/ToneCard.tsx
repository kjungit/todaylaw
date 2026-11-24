/**
 * 색 면 카드 공통 — 피드 카드(SummaryCard) · 상세 상단 · 공유 이미지(lib/cards.tsx)가 같은 규칙을 쓴다.
 *   시행(law)  = 파랑(point)      확정돼 지금 적용되는 법
 *   발의(bill) = 초록(proposed)   아직 바뀔 수 있는 제안
 * 옅은 색 면 + 옅은 같은 색 테두리, 그 위의 살펴볼 점 · 바뀐 곳은 흰 종이 상자로 띄운다.
 */
import { cn } from "@/lib/utils";

export type Tone = "law" | "bill";

export const TONE = {
  law: {
    surface: "border-point/20 bg-point/[0.07]",
    hover: "hover:border-point/60 hover:bg-point/[0.12]",
    ink: "text-point",
    /** 아바타 · 스레드 동그라미 */
    dot: "bg-point/10 text-point",
  },
  bill: {
    surface: "border-proposed/25 bg-proposed/[0.07]",
    hover: "hover:border-proposed/60 hover:bg-proposed/[0.12]",
    ink: "text-proposed",
    dot: "bg-proposed/10 text-proposed",
  },
} as const;

/** 색 면 위의 흰 종이 상자 — 살펴볼 점 / 바뀐 곳 */
export function Paper({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div
      className={cn(
        "rounded-2xl bg-bg px-4 py-3 shadow-[0_1px_3px_rgba(0,0,0,0.06)] dark:bg-white/[0.06] dark:shadow-none",
        className,
      )}
    >
      {children}
    </div>
  );
}

/** 살펴볼 점 — 흰 종이 상자에 붉은 라벨. `large` 는 상세 상단용 */
export function ConcernsPaper({
  text,
  large = false,
  className,
}: {
  text: string;
  large?: boolean;
  className?: string;
}) {
  return (
    <Paper className={cn(large && "px-5 py-4", className)}>
      <p className={cn("font-bold text-red-600 dark:text-red-400", large ? "text-[13px]" : "text-[12px]")}>살펴볼 점</p>
      <p className={cn("mt-1 font-semibold leading-[1.55]", large ? "text-[16px]" : "text-[15px]")}>{text}</p>
    </Paper>
  );
}
