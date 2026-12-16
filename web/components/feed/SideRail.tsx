"use client";

import { Bell, Building2, CalendarDays, FileText, Home, Info, LogIn, Megaphone, Search } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { pathOf, useNavPending } from "@/components/NavPending";
import { ThemeToggle } from "@/components/ThemeToggle";
import { rememberLoginOrigin, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

const NAV = [
  {
    href: "/",
    label: "오늘",
    icon: Home,
    match: (p: string) => p === "/" || p.startsWith("/law"),
  },
  { href: "/search", label: "검색", icon: Search, match: (p: string) => p.startsWith("/search") },
  {
    href: "/calendar",
    label: "캘린더",
    icon: CalendarDays,
    match: (p: string) => p.startsWith("/calendar") || p.startsWith("/date"),
  },
  { href: "/dept", label: "부처별", icon: Building2, match: (p: string) => p.startsWith("/dept") },
  { href: "/bills", label: "발의 법안", icon: FileText, match: (p: string) => p.startsWith("/bill") },
  { href: "/petitions", label: "청원", icon: Megaphone, match: (p: string) => p.startsWith("/petitions") },
  { href: "/keywords", label: "관심 키워드", icon: Bell, match: (p: string) => p.startsWith("/keywords") },
  { href: "/about", label: "소개", icon: Info, match: (p: string) => p.startsWith("/about") },
];

/**
 * 왼쪽 메인 메뉴 (데스크톱 시안).
 *   md  : 아이콘만 (72px)
 *   lg+ : 아이콘 + 글자 (240px)
 *   md 미만에서는 숨기고, 각 화면 헤더(뒤로가기 · 홈 상단바)가 대신한다.
 */
export function SideRail() {
  const { target } = useNavPending();
  const here = usePathname();
  // 누르는 즉시 갈 메뉴를 강조한다
  const pathname = target ? pathOf(target) : here;
  return (
    <nav
      aria-label="메인 메뉴"
      className="sticky top-0 hidden h-dvh shrink-0 flex-col gap-1.5 overflow-y-auto px-3 pb-6 pt-3 md:flex md:w-[76px] lg:w-[240px]"
    >
      <Link
        href="/"
        aria-label="오늘의 법 홈"
        className="flex min-h-[56px] items-center justify-center gap-2.5 rounded-full px-4 lg:justify-start"
      >
        <span className="h-3.5 w-3.5 shrink-0 rounded-full bg-point lg:hidden" aria-hidden />
        {/* 로고 원본 비율 유지 — 라이트/다크용 이미지를 테마에 따라 교체 */}
        <img src="/images/logo-light.png" alt="오늘의 법" className="hidden h-8 w-auto lg:inline dark:lg:hidden" />
        <img src="/images/logo-dark.png" alt="오늘의 법" className="hidden h-8 w-auto dark:lg:inline" />
      </Link>

      {NAV.map(({ href, label, icon: Icon, match }) => {
        const active = match(pathname);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            title={label}
            className={cn(
              "flex min-h-[52px] items-center justify-center gap-4 rounded-full px-4 text-[18px] transition-colors hover:bg-sunken lg:justify-start",
              active ? "bg-sunken font-bold" : "font-medium",
            )}
          >
            <Icon className="h-6 w-6 shrink-0" strokeWidth={active ? 2.2 : 1.8} />
            <span className="hidden lg:inline">{label}</span>
          </Link>
        );
      })}

      <AuthRailButton />
      <ThemeToggle variant="rail" />
    </nav>
  );
}

/** 레일 하단 버튼 — 비로그인 [로그인], 로그인 후에는 [마이페이지]. */
function AuthRailButton() {
  const { loggedIn, nickname } = useAuth();

  if (loggedIn) {
    return (
      <Link
        href="/me"
        title="마이페이지"
        className="mt-3.5 flex h-[52px] items-center justify-center gap-2.5 rounded-full bg-sunken px-4 text-[16px] font-bold hover:opacity-90 lg:justify-start"
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-text text-[13px] font-bold text-bg">
          {(nickname ?? "나").slice(0, 1)}
        </span>
        <span className="hidden truncate lg:inline">마이페이지</span>
      </Link>
    );
  }
  return (
    <Link
      href="/login"
      onClick={rememberLoginOrigin}
      className="mt-3.5 flex h-[52px] items-center justify-center rounded-full bg-text text-[16px] font-bold text-bg hover:opacity-90"
    >
      <LogIn className="h-5 w-5 lg:hidden" aria-label="로그인" />
      <span className="hidden lg:inline">로그인</span>
    </Link>
  );
}
