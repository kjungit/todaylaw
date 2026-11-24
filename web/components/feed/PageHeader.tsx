import { ArrowLeft, Bell, Search, X } from "lucide-react";
import Link from "next/link";

import { AuthChip } from "@/components/AuthChip";
import { ThemeToggle } from "@/components/ThemeToggle";

/**
 * 화면 헤더 (뒤로가기 · 제목 · 부제). 스크롤해도 위에 붙어 있다.
 * 탭이 있는 화면은 children 으로 탭을 넘긴다 → 헤더 높이 52 + 48 = 100px.
 */
export function PageHeader({
  title,
  titleAs: Title = "h1",
  subtitle,
  backHref,
  close = false,
  right,
  children,
}: {
  title: string;
  /** 본문에 그 화면의 진짜 제목(법령명 등)이 h1 으로 있으면 "p" */
  titleAs?: "h1" | "p";
  subtitle?: string;
  backHref?: string;
  close?: boolean;
  right?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-bg/90 backdrop-blur">
      <div className="flex h-[52px] items-center gap-2 px-1.5">
        {backHref ? (
          <Link
            href={backHref}
            aria-label={close ? "닫기" : "뒤로"}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full hover:bg-sunken"
          >
            {close ? <X className="h-[22px] w-[22px]" strokeWidth={1.8} /> : <ArrowLeft className="h-[22px] w-[22px]" strokeWidth={1.8} />}
          </Link>
        ) : (
          <span className="w-2.5" />
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <Title className="truncate text-[17px] font-bold leading-tight">{title}</Title>
          {subtitle && <p className="truncate text-[12px] text-muted">{subtitle}</p>}
        </div>
        {right}
      </div>
      {children}
    </header>
  );
}

/**
 * 홈 헤더.
 *   모바일 : [로그인]  오늘의 법  [검색][알림][다크]
 *   md+    : "오늘" 제목 (로그인·다크는 왼쪽 메뉴에)
 */
export function HomeHeader({ titleAs = "h1", children }: { titleAs?: "h1" | "p"; children?: React.ReactNode }) {
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-bg/90 backdrop-blur">
      {/* 모바일 상단바엔 로고만 있어서 화면 제목은 글로 따로 둔다 */}
      {titleAs === "h1" && <h1 className="sr-only">오늘의 법 — 오늘부터 시행되는 법과 발의된 법안</h1>}
      <div className="relative flex h-[52px] items-center justify-between pl-4 pr-1.5 md:hidden">
        <AuthChip />
        <Link href="/" className="absolute left-1/2 -translate-x-1/2" aria-label="오늘의 법 홈">
          <img src="/images/logo-light.png" alt="오늘의 법" className="h-6 w-auto dark:hidden" />
          <img src="/images/logo-dark.png" alt="오늘의 법" className="hidden h-6 w-auto dark:block" />
        </Link>
        <div className="flex">
          <Link
            href="/search"
            aria-label="검색"
            className="flex h-11 w-11 items-center justify-center rounded-full hover:bg-sunken"
          >
            <Search className="h-5 w-5" strokeWidth={1.8} />
          </Link>
          <Link
            href="/keywords"
            aria-label="관심 키워드 알림"
            className="flex h-11 w-11 items-center justify-center rounded-full hover:bg-sunken"
          >
            <Bell className="h-5 w-5" strokeWidth={1.8} />
          </Link>
          <ThemeToggle />
        </div>
      </div>
      <div className="hidden h-[52px] items-center px-4 md:flex">
        <p className="text-[20px] font-bold">오늘</p>
      </div>
      {children}
    </header>
  );
}

/** 헤더 안 오른쪽 아이콘 링크 (날짜별 → 캘린더 등). */
export function HeaderIconLink({ href, label, children }: { href: string; label: string; children: React.ReactNode }) {
  return (
    <Link href={href} aria-label={label} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full hover:bg-sunken">
      {children}
    </Link>
  );
}
