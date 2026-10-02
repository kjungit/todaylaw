"use client";

import { CalendarDays, Gavel, Home, Landmark } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { ThemeToggle } from "@/components/ThemeToggle";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "시행", icon: Home, match: (p: string) => p === "/" || p.startsWith("/law") },
  { href: "/bills", label: "발의", icon: Gavel, match: (p: string) => p.startsWith("/bill") },
  { href: "/calendar", label: "캘린더", icon: CalendarDays, match: (p: string) => p.startsWith("/calendar") },
];

/** 데스크톱 왼쪽 레일 (X 스타일). 모바일에서는 MobileTabBar 가 대신한다. */
export function SideRail() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 hidden h-dvh shrink-0 flex-col justify-between py-3 sm:flex sm:w-[72px] xl:w-[240px]">
      <div className="flex flex-col items-center gap-1 xl:items-stretch">
        <Link
          href="/"
          className="mb-2 flex h-12 items-center gap-2 rounded-full px-3 text-brand hover:bg-sunken"
          aria-label="오늘의 법 홈"
        >
          <Landmark className="h-7 w-7" />
          <span className="hidden text-title-lg font-extrabold tracking-tight xl:inline">오늘의 법</span>
        </Link>
        {NAV.map(({ href, label, icon: Icon, match }) => {
          const active = match(pathname);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex h-12 items-center gap-4 rounded-full px-3 text-title transition-colors hover:bg-sunken",
                active ? "font-extrabold text-text" : "font-medium text-text/80",
              )}
            >
              <Icon className="h-6 w-6" strokeWidth={active ? 2.5 : 2} />
              <span className="hidden xl:inline">{label}</span>
            </Link>
          );
        })}
      </div>
      <div className="flex justify-center xl:justify-start xl:px-1">
        <ThemeToggle />
      </div>
    </header>
  );
}

/** 모바일 하단 탭바. */
export function MobileTabBar() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="주요 메뉴"
      className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-3 border-t border-border bg-bg/95 pb-[env(safe-area-inset-bottom)] backdrop-blur sm:hidden"
    >
      {NAV.map(({ href, label, icon: Icon, match }) => {
        const active = match(pathname);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex h-14 flex-col items-center justify-center gap-0.5 text-[11px]",
              active ? "font-bold text-text" : "text-muted",
            )}
          >
            <Icon className="h-6 w-6" strokeWidth={active ? 2.5 : 2} />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

/** 모바일 상단 바 — 로고와 테마 토글만. */
export function MobileTopBar() {
  return (
    <div className="flex items-center justify-between px-4 pt-2 sm:hidden">
      <Link href="/" className="flex items-center gap-1.5 text-brand">
        <Landmark className="h-6 w-6" />
        <span className="text-title font-extrabold tracking-tight">오늘의 법</span>
      </Link>
      <ThemeToggle />
    </div>
  );
}
