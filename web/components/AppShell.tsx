"use client";

import { usePathname } from "next/navigation";

import { NavPendingProvider, RouteSwap } from "@/components/NavPending";

/**
 * 루트 셸 분기 — 관리자 화면(/admin/*)은 사용자 피드 셸(왼쪽 메인 메뉴·최대 폭)을 쓰지 않는다.
 * SideRail 은 서버 레이아웃이 만든 걸 그대로 받아 그린다(여기서 import 하면 클라이언트 번들이 커진다).
 */
export function AppShell({ rail, children }: { rail: React.ReactNode; children: React.ReactNode }) {
  const pathname = usePathname();
  if (pathname.startsWith("/admin")) return <>{children}</>;
  return (
    <NavPendingProvider>
      <div className="app-shell mx-auto flex max-w-shell justify-center">
        {rail}
        <div className="min-w-0 flex-1">
          <RouteSwap>{children}</RouteSwap>
        </div>
      </div>
    </NavPendingProvider>
  );
}
