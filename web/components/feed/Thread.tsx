import Link from "next/link";

import { cn } from "@/lib/utils";

/**
 * AI 해설 아래 "살펴볼 점" — 시행되면 문제가 되거나 우려될 수 있는 점 1~2문장 (요약 v6~).
 * 찬반이 아니라 "걸릴 수 있는 부분"이라 경고색 대신 포인트색 세로선만 준다.
 */
export function Concerns({ text }: { text: string }) {
  return (
    <div className="mt-1.5 rounded-xl border border-point/25 bg-point/[0.06] px-4 py-3">
      <div className="mb-1 text-[13px] font-bold text-point">살펴볼 점</div>
      <p className="text-[15px] font-medium leading-[1.65]">{text}</p>
    </div>
  );
}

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
  children,
}: {
  label: string;
  title: string;
  sub?: string;
  last?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section className="flex gap-3">
      <span className="flex w-10 shrink-0 flex-col items-center">
        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-avatar text-[12px] font-bold">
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
