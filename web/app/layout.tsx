import { GoogleAnalytics } from "@next/third-parties/google";
import type { Metadata, Viewport } from "next";

import { AppShell } from "@/components/AppShell";
import { SideRail } from "@/components/feed/SideRail";
import { HeadScripts } from "@/components/HeadScripts";
import { THEME_INIT_SCRIPT } from "@/components/ThemeToggle";
import { FEED_VIEW_INIT_SCRIPT } from "@/lib/feed-view-init";
import { SITE_DESCRIPTION, verificationMeta } from "@/lib/seo";
import { SITE_URL } from "@/lib/site";

import "./globals.css";


export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: "오늘의 법", template: "%s · 오늘의 법" },
  description: SITE_DESCRIPTION,
  applicationName: "오늘의 법",
  appleWebApp: { capable: true, title: "오늘의 법", statusBarStyle: "default" },
  openGraph: {
    siteName: "오늘의 법",
    locale: "ko_KR",
    type: "website",
  },
  // 트위터(X)는 기본 설정이 없으면 작은 썸네일 카드가 된다. 이미지는 og:image 를 따른다.
  twitter: { card: "summary_large_image" },
  verification: verificationMeta(),
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#FFFFFF" },
    { media: "(prefers-color-scheme: dark)", color: "#000000" },
  ],
};

const HEAD_SCRIPTS = [
  { attr: "data-theme", code: THEME_INIT_SCRIPT },
  { attr: "data-feed-view", code: FEED_VIEW_INIT_SCRIPT },
];

/**
 * 셸 (디자인 캔버스 · 데스크톱 1440 / 모바일 390).
 *   md 미만 : 화면 하나 — 각 화면 헤더가 뒤로가기·홈 상단바를 그린다
 *   md+     : 왼쪽 메인 메뉴 + 가운데 컬럼 (+ xl 에서 오른쪽 aside, Columns 가 그린다)
 * `modal` 은 로그인 같은 가로채기 라우트(@modal/(.)login)가 보던 화면 위에 뜨는 자리.
 */
export default function RootLayout({
  children,
  modal,
}: {
  children: React.ReactNode;
  modal: React.ReactNode;
}) {
  return (
    <html lang="ko" suppressHydrationWarning>
      <head>
        {/* SSR + ISR 에서 다크모드 깜빡임(FOUC)을 막으려면 <head> 인라인 스크립트로 먼저 적용한다. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        {/* 피드 카드/리스트 보기 — 카드는 컬럼이 넓어져서 레이아웃도 먼저 정해 둔다 */}
        <script dangerouslySetInnerHTML={{ __html: FEED_VIEW_INIT_SCRIPT }} />
        {/* 화면마다 alternates(canonical)를 따로 정해 메타데이터로 두면 덮어써진다 — 모든 화면에 RSS 를 알리려고 직접 둔다 */}
        <link rel="alternate" type="application/rss+xml" title="오늘의 법" href="/rss.xml" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        {/* 한글 글리프는 unicode-range 로 쪼개져 있어 쓰는 글자 묶음만 받는다 */}
        {/* eslint-disable-next-line @next/next/no-page-custom-font -- App Router 루트 레이아웃이라 전 페이지 공통 */}
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+KR:wght@400;500;600;700&display=swap"
        />
      </head>
      <body className="min-h-dvh bg-bg text-text antialiased">
        <HeadScripts scripts={HEAD_SCRIPTS} />
        <AppShell rail={<SideRail />}>{children}</AppShell>
        {modal}
        {/* GA4 — 측정 ID 가 있을 때만 로드. 클라이언트 라우팅 페이지뷰는 라이브러리가 자동 전송. */}
        {process.env.NEXT_PUBLIC_GA_ID && <GoogleAnalytics gaId={process.env.NEXT_PUBLIC_GA_ID} />}
      </body>
    </html>
  );
}
