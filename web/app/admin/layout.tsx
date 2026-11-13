import type { Metadata } from "next";

import { AdminShell } from "@/components/admin/AdminShell";

export const metadata: Metadata = {
  title: { default: "관리자", template: "%s · 관리자 · 오늘의 법" },
  robots: { index: false, follow: false },
};

/** 관리자 화면 — 사용자 피드 셸과 분리된 별도 레이아웃 (AppShell 이 /admin 에선 SideRail 을 빼 준다). */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <AdminShell>{children}</AdminShell>;
}
