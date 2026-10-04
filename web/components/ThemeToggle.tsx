"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

type Theme = "light" | "dark";

/**
 * 다크모드 토글.
 *
 * 선택값은 localStorage 에 저장하고, 선택이 없으면 시스템 설정을 따른다.
 * 최초 적용은 `layout.tsx` 의 인라인 스크립트가 <head> 에서 먼저 한다(FOUC 방지).
 */
export function ThemeToggle({ variant = "icon" }: { variant?: "icon" | "rail" }) {
  const [theme, setTheme] = useState<Theme | null>(null);

  useEffect(() => {
    const attr = document.documentElement.dataset.theme as Theme | undefined;
    if (attr) {
      setTheme(attr);
      return;
    }
    setTheme(window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  }, []);

  function toggle() {
    const next: Theme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      /* 사생활 보호 모드 등에서 실패할 수 있다 — 동작은 계속되어야 한다 */
    }
  }

  const label = theme === "dark" ? "라이트 모드" : "다크 모드";
  const Icon = theme === "dark" ? Sun : Moon;

  if (variant === "rail") {
    return (
      <button
        type="button"
        onClick={toggle}
        aria-label={`${label}로 전환`}
        className="flex h-11 items-center justify-center gap-2 rounded-full border border-border text-[14px] font-semibold hover:bg-sunken lg:w-full"
      >
        <Icon className="h-[18px] w-[18px]" strokeWidth={1.8} />
        <span className="hidden lg:inline">{label}</span>
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={toggle}
      // 터치 타겟 최소 44×44px
      className="inline-flex h-11 w-11 items-center justify-center rounded-full text-text hover:bg-sunken"
      aria-label={theme === "dark" ? "라이트 모드로 전환" : "다크 모드로 전환"}
      title={theme === "dark" ? "라이트 모드" : "다크 모드"}
    >
      <Icon className="h-5 w-5" strokeWidth={1.8} />
    </button>
  );
}

/** <head> 에 인라인으로 넣어 테마를 선적용한다. ISR 캐싱과 함께 쓰므로 특히 중요하다. */
export const THEME_INIT_SCRIPT = `
(function () {
  try {
    var t = localStorage.getItem("theme");
    if (t === "dark" || t === "light") document.documentElement.dataset.theme = t;
  } catch (e) {}
})();
`;
