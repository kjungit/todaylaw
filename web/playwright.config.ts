import { defineConfig } from "@playwright/test";

/**
 * 웹 스모크 테스트 — 픽스처 데이터로 띄운 API · 웹을 실제 브라우저로 연다.
 * 서버는 여기서 띄우지 않는다. CI 는 워크플로가, 로컬은 DEVELOPMENT.md 순서대로 먼저 띄운다.
 *
 *   SMOKE_BASE_URL  웹 주소 (기본 http://localhost:3000)
 *   PW_CHANNEL      설치된 브라우저를 쓸 때 (예: chrome). 비우면 Playwright 의 chromium
 */
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    baseURL: process.env.SMOKE_BASE_URL ?? "http://localhost:3000",
    channel: process.env.PW_CHANNEL || undefined,
  },
  projects: [
    { name: "mobile", use: { viewport: { width: 390, height: 844 } } },
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
  ],
});
