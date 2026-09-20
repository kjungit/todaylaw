import type { Config } from "tailwindcss";

/**
 * 색은 전부 CSS 변수를 가리킨다. 라이트/다크 전환은 `globals.css` 의 토큰 재정의로만
 * 일어나고, 컴포넌트 코드에는 `dark:` 분기가 거의 등장하지 않는다.
 */
const config: Config = {
  darkMode: ["class", '[data-theme="dark"]'],
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        surface: "var(--surface)",
        sunken: "var(--surface-sunken)",
        border: "var(--border)",
        text: "var(--text)",
        muted: "var(--text-muted)",
        brand: "var(--brand)",
        "brand-soft": "var(--brand-soft)",
        // 상태색은 브랜드와 분리한다. 전부 갈색으로 칠하면 상태 구분이 죽는다.
        proposed: "var(--status-proposed)",
        effective: "var(--status-effective)",
        upcoming: "var(--status-upcoming)",
        discarded: "var(--status-discarded)",
      },
      fontFamily: {
        sans: ["Pretendard Variable", "Pretendard", "system-ui", "sans-serif"],
      },
      fontSize: {
        display: ["1.75rem", { lineHeight: "1.25", fontWeight: "700" }],
        "display-lg": ["2.25rem", { lineHeight: "1.2", fontWeight: "700" }],
        title: ["1.25rem", { lineHeight: "1.4", fontWeight: "700" }],
        "title-lg": ["1.5rem", { lineHeight: "1.35", fontWeight: "700" }],
        "body-lg": ["1rem", { lineHeight: "1.7" }],
        body: ["0.9375rem", { lineHeight: "1.7" }],
        caption: ["0.8125rem", { lineHeight: "1.6", fontWeight: "500" }],
        micro: ["0.75rem", { lineHeight: "1.5", fontWeight: "500" }],
      },
      maxWidth: { content: "1200px", prose: "34rem" },
    },
  },
  plugins: [],
};

export default config;
