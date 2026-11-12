/**
 * <head> 인라인 — 카드 보기는 피드 컬럼을 넓게(2~3열) 쓰므로 레이아웃이 hydration 전에 정해져야
 * 화면이 덜컹이지 않는다. globals.css 의 `html[data-feed-view]` 규칙이 이 값을 본다.
 * (서버 레이아웃이 import 하므로 React 훅이 있는 lib/feed-view.ts 와 분리)
 */
export const FEED_VIEW_STORAGE_KEY = "feed_view";

export const FEED_VIEW_INIT_SCRIPT = `
(function () {
  try {
    var v = localStorage.getItem("${FEED_VIEW_STORAGE_KEY}");
    document.documentElement.dataset.feedView = v === "list" ? "list" : "card";
  } catch (e) { document.documentElement.dataset.feedView = "card"; }
})();
`;
