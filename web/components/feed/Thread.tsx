import Link from "next/link";

import { TONE, type Tone } from "@/components/ToneCard";
import { cn } from "@/lib/utils";

/**
 * 상세 화면 스레드 한 단락 (LawFeed / BillFeed 보드).
 *   (라벨 원 40) ─ 제목 · 부제
 *        │        본문
 *        │
 * 마지막 단락은 `last` 로 세로줄을 뺀다.
 */
export function ThreadSection({
  label,
  title,
  sub,
  last = false,
  tone,
  children,
}: {
  /** 종류색 동그라미 — 상세 상단 카드와 같은 색 (없으면 회색) */
  tone?: Tone;
  label: string;
  title: string;
  sub?: string;
  last?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section className="flex gap-3">
      <span className="flex w-10 shrink-0 flex-col items-center">
        <span className={cn("flex h-10 w-10 items-center justify-center rounded-full text-[12px] font-bold", tone ? TONE[tone].dot : "bg-avatar")}>
          {label}
        </span>
        {!last && <span className="my-1 w-0.5 flex-1 bg-border" aria-hidden />}
      </span>
      <div className={cn("flex min-w-0 flex-1 flex-col gap-2.5 pb-5")}>
        <h2 className="pt-2.5 text-[14px]">
          <b className="font-bold">{title}</b>
          {sub && <span className="text-muted"> · {sub}</span>}
        </h2>
        {children}
      </div>
    </section>
  );
}

/** 상세 하단 큰 버튼 — 채움(primary) / 테두리(outline). */
export function BigButton({
  href,
  external = false,
  outline = false,
  children,
}: {
  href: string;
  external?: boolean;
  outline?: boolean;
  children: React.ReactNode;
}) {
  const cls = cn(
    "flex h-12 items-center justify-center gap-2 rounded-full text-[15px] font-bold",
    outline ? "border border-border hover:bg-sunken" : "bg-text text-bg hover:opacity-90",
  );
  return external ? (
    <a href={href} target="_blank" rel="noreferrer" className={cls}>
      {children}
    </a>
  ) : (
    <Link href={href} className={cls}>
      {children}
    </Link>
  );
}
