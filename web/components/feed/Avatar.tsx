import Link from "next/link";

import { cn } from "@/lib/utils";

const SIZE = {
  32: "h-8 w-8 text-[12px]",
  36: "h-9 w-9 text-[12px]",
  40: "h-10 w-10 text-[13px]",
  44: "h-11 w-11 text-[14px]",
  64: "h-16 w-16 text-[18px]",
} as const;

/** 이니셜 원형 아바타 — 뉴트럴 회색 바탕 (디자인 캔버스). `href` 를 주면 부처 화면으로 링크. */
export function InitialAvatar({
  text,
  size = 40,
  href,
  className,
}: {
  text: string;
  size?: keyof typeof SIZE;
  href?: string;
  className?: string;
}) {
  const cls = cn(
    "flex shrink-0 items-center justify-center rounded-full bg-avatar font-bold",
    SIZE[size],
    className,
  );
  return href ? (
    <Link href={href} className={cn(cls, "relative z-10 hover:opacity-80")} aria-label={`${text} 부처 보기`}>
      {text}
    </Link>
  ) : (
    <span className={cls} aria-hidden>
      {text}
    </span>
  );
}
