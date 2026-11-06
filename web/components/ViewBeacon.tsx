"use client";

import { useEffect } from "react";

import { API_BASE } from "@/lib/api";

/**
 * 조회수 비콘 — 상세 화면이 뜨면 1회 쏜다. 같은 기기에서는 하루 1회만
 * (localStorage dedupe). 상세는 ISR 캐시라 서버에서는 셀 수 없다.
 */
export function ViewBeacon({ targetType, targetId }: { targetType: "law" | "bill"; targetId: string }) {
  useEffect(() => {
    const day = new Date().toLocaleDateString("sv"); // YYYY-MM-DD, 사용자 시간대 기준
    const key = `viewed:${targetType}:${targetId}:${day}`;
    try {
      if (localStorage.getItem(key)) return;
      // 지난 날짜의 비콘 기록은 그때그때 지워 저장소가 늘어나지 않게 한다
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const k = localStorage.key(i);
        if (k?.startsWith("viewed:") && !k.endsWith(day)) localStorage.removeItem(k);
      }
      localStorage.setItem(key, "1");
    } catch {
      /* 저장소가 막혀 있으면(사생활 보호 모드) dedupe 없이 1회만 보낸다 */
    }
    fetch(`${API_BASE}/api/views`, {
      method: "POST",
      keepalive: true,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_type: targetType, target_id: targetId }),
    }).catch(() => {
      /* 비콘 실패는 무시 — 화면 동작과 무관하다 */
    });
  }, [targetType, targetId]);
  return null;
}
