"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, createContext, useContext, useEffect, useMemo, useState } from "react";

import { RouteSkeleton, hasRouteSkeleton } from "@/components/feed/RouteSkeleton";
import { cn } from "@/lib/utils";

/**
 * 이동 중 표시 — 링크를 누르는 즉시 갈 화면 모양의 스켈레톤을 보여 준다.
 *
 * loading.tsx 를 쓰지 않는 이유 두 가지:
 *   1) ?탭 · ?쪽 · ?달만 바뀌는 이동에서 응답이 나뉘어 오면 전환이 끝나지 않고 멈춘다
 *      (2026-11-25 실측: 캐시가 빈 첫 요청 25번 중 21번. loading.tsx 를 빼면 0번).
 *   2) 응답이 200 으로 먼저 나가서 없는 주소에 404 를 붙일 수 없다.
 *
 * 이동 자체는 Next Link 에 그대로 맡기고 여기서는 "어디로 가는 중"만 기억한다.
 * 주소가 바뀌면 지운다. 실패하거나 취소돼도 화면이 묶이지 않게 시간 제한을 둔다.
 */
const GIVE_UP_MS = 15_000;

type Nav = { target: string | null; start: (href: string) => void };

const NavContext = createContext<Nav>({ target: null, start: () => {} });

export const useNavPending = () => useContext(NavContext);

export const pathOf = (href: string) => href.split(/[?#]/)[0];

/** 주소가 바뀌면 알린다. useSearchParams 때문에 정적 화면이 통째로 클라이언트 렌더가 되지 않게 따로 뗀다. */
function UrlWatcher({ onChange }: { onChange: () => void }) {
  const url = `${usePathname()}?${useSearchParams()}`;
  useEffect(onChange, [url, onChange]);
  return null;
}

export function NavPendingProvider({ children }: { children: React.ReactNode }) {
  const [target, setTarget] = useState<string | null>(null);
  const clear = useMemo(() => () => setTarget(null), []);

  useEffect(() => {
    if (!target) return;
    const timer = setTimeout(clear, GIVE_UP_MS);
    return () => clearTimeout(timer);
  }, [target, clear]);

  // 뒤로·앞으로 가기는 저장된 화면이 바로 뜬다
  useEffect(() => {
    window.addEventListener("popstate", clear);
    return () => window.removeEventListener("popstate", clear);
  }, [clear]);

  const value = useMemo<Nav>(() => ({ target, start: setTarget }), [target]);

  /** 앱 안 링크 클릭을 한곳에서 본다 — 새 탭 · 다운로드 · 바깥 주소 · 같은 주소는 뺀다. */
  function onClick(e: React.MouseEvent) {
    // Link 는 스스로 이동하려고 기본 동작을 막는다(defaultPrevented). 막지 않은 건 보통 링크라 브라우저에 맡긴다
    if (!e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = (e.target as Element).closest?.("a");
    if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download") || a.origin !== location.origin) return;
    const href = a.pathname + a.search;
    if (href === location.pathname + location.search) return;
    const samePage = a.pathname === location.pathname;
    if (!samePage && !hasRouteSkeleton(a.pathname)) return;
    setTarget(href);
  }

  return (
    <NavContext.Provider value={value}>
      <Suspense fallback={null}>
        <UrlWatcher onChange={clear} />
      </Suspense>
      <div onClick={onClick}>{children}</div>
    </NavContext.Provider>
  );
}

/**
 * 원래 내용 위에 스켈레톤을 덮는다. 내용은 자리를 차지한 채 보이지만 않게 둔다 —
 * 빼거나 스크롤을 옮기면 브라우저가 그 위치를 저장해, 뒤로 갔을 때 보던 자리로 못 돌아간다.
 */
function Cover({ on, top, skeleton, children }: { on: boolean; top: string; skeleton: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="relative">
      {on && (
        <div className={cn("sticky z-[15] h-0", top)}>
          <div aria-busy="true" className="h-dvh overflow-hidden bg-bg">
            {skeleton}
          </div>
        </div>
      )}
      <div className={on ? "invisible" : undefined}>{children}</div>
    </div>
  );
}

/** 화면 자리 — 다른 화면으로 가는 중이면 그 화면의 스켈레톤. */
export function RouteSwap({ children }: { children: React.ReactNode }) {
  const { target } = useNavPending();
  const here = usePathname();
  const leaving = !!target && pathOf(target) !== here;
  return (
    <Cover on={leaving} top="top-0" skeleton={leaving && <RouteSkeleton path={pathOf(target)} />}>
      {children}
    </Cover>
  );
}

/** 같은 화면 안에서 바뀌는 부분(탭 · 쪽 · 달 · 버전). 이동 중에는 `fallback`. `top` 은 붙어 있는 헤더 높이. */
export function PendingSwap({
  fallback,
  top = 52,
  children,
}: {
  fallback: React.ReactNode;
  top?: 52 | 100;
  children: React.ReactNode;
}) {
  const { target } = useNavPending();
  const here = usePathname();
  const pending = !!target && pathOf(target) === here;
  return (
    <Cover on={pending} top={top === 100 ? "top-[100px]" : "top-[52px]"} skeleton={pending && fallback}>
      {children}
    </Cover>
  );
}
