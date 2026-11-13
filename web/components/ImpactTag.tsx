/**
 * 영향도 꼬리표 — AI 요약(v5~)이 매긴 "누구에게 체감되는 변화인가".
 * life 생활 / business 사업자·직군 / public 행정 내부 / formal 형식 정비(체감 없음). 옛 요약은 null.
 */
export const IMPACT: Record<string, { label: string; cls: string; hint: string }> = {
  life: { label: "생활", cls: "bg-point/10 text-point", hint: "국민 생활에 직접 영향" },
  business: {
    label: "사업자",
    cls: "bg-amber-500/10 text-amber-700 dark:text-amber-400",
    hint: "사업자·특정 직군에 영향",
  },
  public: { label: "행정", cls: "bg-sunken text-muted", hint: "행정·공공기관 내부 절차" },
  formal: { label: "형식 정비", cls: "bg-sunken text-muted", hint: "용어·조문 정리, 체감 변화 없음" },
};

/** 생활 밀접 — 관리자가 SNS 에 올릴 만한 것(생활·사업자). */
export function isCloseToLife(impact: string | null | undefined): boolean {
  return impact === "life" || impact === "business";
}

export function ImpactTag({ impact, size = 11 }: { impact: string | null | undefined; size?: 11 | 12 }) {
  const spec = impact ? IMPACT[impact] : undefined;
  if (!spec) return null;
  return (
    <span
      title={spec.hint}
      className={`inline-flex shrink-0 items-center rounded-md px-1.5 py-0.5 font-semibold leading-none ${spec.cls} ${size === 12 ? "text-[12px]" : "text-[11px]"}`}
    >
      {spec.label}
    </span>
  );
}
