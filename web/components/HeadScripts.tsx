"use client";

import { useLayoutEffect } from "react";

/**
 * <head> 인라인 스크립트(테마 · 카드/리스트 보기)의 보험.
 * 404 · 오류 화면은 서버가 빈 껍데기만 주고 브라우저에서 통째로 그려서, 화면에 끼워진 <script> 가 실행되지 않는다.
 * 그러면 data-theme 이 비어 배경은 다크인데 로고는 라이트가 되고, 다른 화면으로 가도 새로고침 전까지 남는다.
 * 첫 칠 전에 확인해서 빠졌으면 같은 스크립트를 실행한다.
 */
export function HeadScripts({ scripts }: { scripts: { attr: string; code: string }[] }) {
  useLayoutEffect(() => {
    for (const { attr, code } of scripts) {
      if (document.documentElement.hasAttribute(attr)) continue;
      const el = document.createElement("script");
      el.textContent = code;
      document.head.appendChild(el).remove();
    }
  }, [scripts]);
  return null;
}
