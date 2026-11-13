"use client";

import { Activity, ExternalLink, History, Loader2, Send, Settings, Share2 } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { getToken, logout, useAuth } from "@/lib/auth";
import { AdminError, adminFetch } from "@/lib/admin";
import type { MeOut } from "@/lib/types";

const NAV = [
  { href: "/admin", label: "운영 현황", icon: Activity },
  { href: "/admin/posts", label: "게시 관리", icon: Send },
  { href: "/admin/history", label: "게시 이력", icon: History },
  { href: "/admin/social", label: "SNS 연결", icon: Share2 },
  { href: "/admin/settings", label: "운영 설정", icon: Settings },
];

type Gate = "checking" | "ok" | "forbidden";

/**
 * 관리자 셸 — 왼쪽 메뉴(md+) / 위쪽 탭(모바일) + 관리자 확인.
 * 모든 내용은 관리자로 로그인한 브라우저에서만 그린다. 비로그인은 /login, 관리자가 아니면 안내만.
 */
export function AdminShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { nickname } = useAuth();
  const [gate, setGate] = useState<Gate>("checking");

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    adminFetch<MeOut>("/api/auth/me")
      .then((me) => setGate(me.is_admin ? "ok" : "forbidden"))
      .catch((e) => {
        if (!(e instanceof AdminError && e.status === 401)) setGate("forbidden");
      });
  }, [router]);

  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col border-b border-border bg-sunken md:w-[220px] md:border-b-0 md:border-r">
        <div className="flex items-center justify-between px-4 py-3 md:py-4">
          <Link href="/admin" className="text-[15px] font-bold">
            오늘의 법 <span className="rounded-md bg-text px-1.5 py-0.5 text-[11px] text-bg">관리자</span>
          </Link>
          <Link href="/" className="inline-flex items-center gap-1 text-[12px] text-muted hover:underline md:hidden">
            사이트 <ExternalLink className="h-3 w-3" />
          </Link>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-2 pb-2 md:flex-col md:px-2 md:pb-0">
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/admin" ? pathname === href : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                className={`flex h-10 shrink-0 items-center gap-2 rounded-xl px-3 text-[14px] font-semibold ${
                  active ? "bg-text text-bg" : "text-muted hover:bg-border/60"
                }`}
              >
                <Icon className="h-4 w-4" strokeWidth={2} />
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-auto hidden flex-col gap-2 border-t border-border px-4 py-3 text-[12px] text-muted md:flex">
          <span className="truncate">{nickname ?? "관리자"}</span>
          <Link href="/" className="inline-flex items-center gap-1 hover:underline">
            사이트로 가기 <ExternalLink className="h-3 w-3" />
          </Link>
          <button
            type="button"
            onClick={() => {
              logout();
              router.replace("/");
            }}
            className="self-start hover:underline"
          >
            로그아웃
          </button>
        </div>
      </aside>

      <main className="min-w-0 flex-1 px-4 py-5 md:px-8 md:py-7">
        <div className="mx-auto w-full max-w-[1080px]">
          {gate === "checking" && (
            <p className="flex items-center gap-2 text-[14px] text-muted">
              <Loader2 className="h-4 w-4 animate-spin" /> 확인 중
            </p>
          )}
          {gate === "forbidden" && (
            <div className="rounded-2xl border border-border p-5 text-[14px]">
              <p className="font-bold">관리자 계정이 아니에요.</p>
              <p className="mt-1 text-muted">
                관리자로 쓰려면 API 의 <code>ADMIN_USER_IDS</code> 에 이 계정 id 를 넣어야 합니다 (.docs/12 D).
              </p>
            </div>
          )}
          {gate === "ok" && children}
        </div>
      </main>
    </div>
  );
}

/** 관리자 화면 공통 머리 — 제목 + 오른쪽 도구 자리. */
export function AdminHeading({
  title,
  description,
  right,
}: {
  title: string;
  description?: string;
  right?: React.ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[22px] font-bold leading-tight">{title}</h1>
        {description && <p className="mt-1 text-[13px] text-muted">{description}</p>}
      </div>
      {right}
    </div>
  );
}
