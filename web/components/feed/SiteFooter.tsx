import { TriangleAlert } from "lucide-react";
import Link from "next/link";

import { formatStamp, formatStampShort, getHealth, lastSync } from "@/lib/health";
import { cn } from "@/lib/utils";

const SOURCES = {
  law: "국가법령정보센터",
  bill: "열린국회정보",
  both: "국가법령정보센터 · 열린국회정보",
} as const;

/**
 * 사이트 푸터 — '마지막 업데이트'를 늘 노출한다.
 * 수집이 조용히 죽으면 사이트는 멀쩡히 뜨면서 어제 데이터를 보여준다. 이게 최대 운영 리스크다.
 *
 *   full  : 홈 (출처 둘 + AI 면책 + 소개·문의)
 *   short : 다른 화면 (업데이트 + 출처)
 *   aside : 데스크톱 오른쪽 맨 아래
 * 본문 안 푸터는 xl 이상에서 숨는다 — 거기선 aside 푸터가 대신한다.
 */
export async function SiteFooter({
  variant = "short",
  source = "both",
}: {
  variant?: "full" | "short" | "aside";
  source?: keyof typeof SOURCES;
}) {
  const health = await getHealth();
  const last = lastSync(health);
  const rich = variant !== "short";

  return (
    <footer
      className={cn(
        "flex flex-col gap-1 text-[12px] leading-relaxed text-muted",
        variant === "aside" ? "px-1" : "px-4 pb-7 pt-5 xl:hidden",
      )}
    >
      <span className="font-semibold text-text">
        {last ? `마지막 업데이트 ${formatStamp(last)}` : "아직 업데이트 기록이 없습니다"}
      </span>
      <span>출처: {SOURCES[rich ? "both" : source]}</span>
      {health?.data_source === "fixture" && <span>샘플 데이터로 보는 중입니다</span>}
      {rich && (
        <>
          <span>AI 해설은 참고용이며 법적 효력이 없습니다</span>
          <span className="mt-1 flex gap-3">
            <Link href="/about" className="underline-offset-2 hover:underline">
              소개
            </Link>
            <Link href="/about#contact" className="underline-offset-2 hover:underline">
              문의
            </Link>
            <Link href="/terms" className="underline-offset-2 hover:underline">
              이용약관
            </Link>
            <Link href="/privacy" className="font-bold text-text underline-offset-2 hover:underline">
              개인정보 처리방침
            </Link>
          </span>
        </>
      )}
    </footer>
  );
}

/** 데이터 정체 배너 (StateStale 보드) — 수집이 멈췄을 때만. */
export async function StaleBanner() {
  const health = await getHealth();
  if (!health?.stale) return null;
  const last = lastSync(health);
  return (
    <div role="status" className="flex gap-2.5 bg-warn-bg px-4 py-3 text-[13px] text-warn-fg">
      <TriangleAlert className="mt-0.5 h-[18px] w-[18px] shrink-0" strokeWidth={1.8} />
      <p className="flex flex-col">
        <b className="font-bold">데이터가 최신이 아닐 수 있습니다</b>
        <span>{last ? `마지막 업데이트 ${formatStampShort(last)} · 복구 중이에요` : "복구 중이에요"}</span>
      </p>
    </div>
  );
}
