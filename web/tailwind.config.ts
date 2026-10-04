import type { Config } from "tailwindcss";
import animate from "tailwindcss-animate";

/**
 * 색은 전부 CSS 변수(R G B 채널)를 가리킨다. 라이트/다크 전환은 `globals.css` 의 토큰 재정의로만.
 * 기존 이름(bg/text/muted/brand…)과 shadcn/ui 이름(background/primary…)을 같은 토큰에 묶는다.
 */
const c = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  darkMode: ["class", '[data-theme="dark"]'],
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: c("bg"),
        surface: c("surface"),
        sunken: c("surface-sunken"),
        border: c("border"),
        text: c("text"),
        // 기존 코드는 text-muted 를 글자색으로 쓴다. shadcn 의 muted-foreground 도 같은 색.
        muted: { DEFAULT: c("text-muted"), foreground: c("text-muted") },
        brand: c("brand"),
        "brand-soft": c("brand-soft"),
        point: c("point"),
        "on-point": c("on-point"),
        avatar: c("avatar"),
        scrim: c("scrim"),
        "warn-bg": c("warn-bg"),
        "warn-fg": c("warn-fg"),
        "switch-off": c("switch-off"),
        proposed: c("status-proposed"),
        effective: c("status-effective"),
        upcoming: c("status-upcoming"),
        discarded: c("status-discarded"),

        // shadcn/ui
        background: c("bg"),
        foreground: c("text"),
        input: c("border"),
        ring: c("point"),
        primary: { DEFAULT: c("text"), foreground: c("bg") },
        secondary: { DEFAULT: c("surface-sunken"), foreground: c("text") },
        accent: { DEFAULT: c("surface-sunken"), foreground: c("text") },
        destructive: { DEFAULT: c("status-discarded"), foreground: c("bg") },
        popover: { DEFAULT: c("surface"), foreground: c("text") },
        card: { DEFAULT: c("surface"), foreground: c("text") },
      },
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      fontFamily: {
        sans: ["IBM Plex Sans KR", "system-ui", "sans-serif"],
      },
      fontSize: {
        display: ["1.75rem", { lineHeight: "1.25", fontWeight: "700" }],
        "display-lg": ["2.25rem", { lineHeight: "1.2", fontWeight: "700" }],
        title: ["1.25rem", { lineHeight: "1.4", fontWeight: "700" }],
        "title-lg": ["1.5rem", { lineHeight: "1.35", fontWeight: "700" }],
        "body-lg": ["1rem", { lineHeight: "1.65" }],
        body: ["0.9375rem", { lineHeight: "1.6" }],
        caption: ["0.8125rem", { lineHeight: "1.5", fontWeight: "500" }],
        micro: ["0.75rem", { lineHeight: "1.5", fontWeight: "500" }],
      },
      maxWidth: { content: "1200px", prose: "34rem", feed: "680px", shell: "1320px" },
    },
  },
  plugins: [animate],
};

export default config;
