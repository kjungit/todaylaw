import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

/** 피드 상단 고정 — 탭([시행] [발의]) + 날짜 이동. */
export function FeedHeader({
  active,
  title,
  subtitle,
  prevHref,
  nextHref,
}: {
  active: "laws" | "bills";
  title?: string;
  subtitle?: string;
  prevHref?: string;
  nextHref?: string;
}) {
  return (
    <div className="sticky top-0 z-20 border-b border-border bg-bg/85 backdrop-blur-md">
      <nav className="grid grid-cols-2" aria-label="피드 종류">
        <Tab href="/" active={active === "laws"}>
          시행
        </Tab>
        <Tab href="/bills" active={active === "bills"}>
          발의
        </Tab>
      </nav>
      {title && (
        <div className="flex items-center gap-2 border-t border-border px-2 py-2">
          {prevHref ? (
            <Link
              href={prevHref}
              aria-label="이전 날"
              className="flex h-9 w-9 items-center justify-center rounded-full hover:bg-sunken"
            >
              <ChevronLeft className="h-5 w-5" />
            </Link>
          ) : (
            <span className="w-9" />
          )}
          <div className="min-w-0 flex-1 text-center">
            <p className="text-body-lg font-bold">{title}</p>
            {subtitle && <p className="text-micro text-muted">{subtitle}</p>}
          </div>
          {nextHref ? (
            <Link
              href={nextHref}
              aria-label="다음 날"
              className="flex h-9 w-9 items-center justify-center rounded-full hover:bg-sunken"
            >
              <ChevronRight className="h-5 w-5" />
            </Link>
          ) : (
            <span className="w-9" />
          )}
        </div>
      )}
    </div>
  );
}

function Tab({ href, active, children }: { href: string; active: boolean; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "relative flex h-12 items-center justify-center text-body font-semibold transition-colors hover:bg-sunken/60",
        active ? "text-text" : "text-muted",
      )}
    >
      {children}
      {active && <span className="absolute bottom-0 h-1 w-14 rounded-full bg-point" />}
    </Link>
  );
}
