/**
 * 피드 보기 방식 — 카드(요약 1장 모양, 기본) · 리스트(게시물 줄).
 * 선택은 localStorage 에 남겨 모든 피드 화면이 같이 따른다. 서버 스냅샷은 항상 카드(hydration 불일치 방지).
 */

import { useSyncExternalStore } from "react";

import { FEED_VIEW_STORAGE_KEY as KEY } from "@/lib/feed-view-init";

export type FeedView = "card" | "list";
const EVENT = "feed-view-change";

export function getFeedView(): FeedView {
  try {
    return localStorage.getItem(KEY) === "list" ? "list" : "card";
  } catch {
    return "card";
  }
}

export function setFeedView(view: FeedView) {
  try {
    localStorage.setItem(KEY, view);
  } catch {
    /* 저장 못 해도 이번 화면에서는 바뀐다 */
  }
  document.documentElement.dataset.feedView = view; // 레이아웃 폭 (globals.css, lib/feed-view-init.ts)
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useFeedView(): FeedView {
  return useSyncExternalStore(subscribe, getFeedView, () => "card");
}
