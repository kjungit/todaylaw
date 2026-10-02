import type { Metadata } from "next";

import { MobileTabBar, MobileTopBar, SideRail } from "@/components/feed/SideRail";
import { THEME_INIT_SCRIPT } from "@/components/ThemeToggle";

import "./globals.css";

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: "오늘의 법", template: "%s · 오늘의 법" },
  description: "오늘부터 시행되는 법을 쉬운 말로 확인하세요.",
  openGraph: {
    siteName: "오늘의 법",
    locale: "ko_KR",
    type: "website",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko" suppressHydrationWarning>
      <head>
        {/*
          SSR + ISR 환경에서 다크모드는 깜빡임(FOUC)이 생긴다.
          <head> 인라인 스크립트로 테마를 먼저 적용해야 한다.
        */}
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <link
          rel="stylesheet"
          href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css"
        />
      </head>
      <body className="min-h-dvh bg-bg text-text antialiased">
        {/* X 스타일 3단: 왼쪽 레일 · 가운데 피드 · 오른쪽 사이드바(페이지가 그린다) */}
        <div className="mx-auto flex max-w-[1280px] justify-center">
          <SideRail />
          <div className="min-w-0 flex-1 pb-20 sm:pb-0">
            <MobileTopBar />
            {children}
          </div>
        </div>
        <MobileTabBar />
      </body>
    </html>
  );
}
