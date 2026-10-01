import type { Metadata } from "next";
import Link from "next/link";

import { THEME_INIT_SCRIPT, ThemeToggle } from "@/components/ThemeToggle";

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
        <header className="sticky top-0 z-10 border-b border-border bg-bg/90 backdrop-blur">
          <div className="mx-auto flex max-w-content items-center gap-3 px-4 py-2">
            <Link href="/" className="text-title text-brand">
              오늘의 법
            </Link>
            <nav className="ml-4 flex gap-4 text-caption text-muted">
              <Link href="/" className="hover:text-text">
                홈
              </Link>
              <Link href="/calendar" className="hover:text-text">
                캘린더
              </Link>
              <Link href="/bills" className="hover:text-text">
                발의 법안
              </Link>
            </nav>
            <div className="ml-auto">
              <ThemeToggle />
            </div>
          </div>
        </header>

        <main className="mx-auto max-w-content px-4 pb-12 pt-6">{children}</main>
      </body>
    </html>
  );
}
