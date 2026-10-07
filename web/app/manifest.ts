import type { MetadataRoute } from "next";

/** 홈 화면에 추가 (PWA). 아이폰은 이렇게 설치해야 웹 알림을 받을 수 있다 — 관심 키워드 화면 안내 참고. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "오늘의 법",
    short_name: "오늘의 법",
    description: "오늘부터 바뀌는 법을 쉬운 말로 알려드려요.",
    lang: "ko",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#FFFFFF",
    theme_color: "#FFFFFF",
    icons: [
      { src: "/icon", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/apple-icon", sizes: "180x180", type: "image/png" },
    ],
  };
}
