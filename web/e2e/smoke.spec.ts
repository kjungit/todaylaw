import { expect, test } from "@playwright/test";

/**
 * 주요 화면이 200 으로 뜨고, 콘솔 에러 · 런타임 에러가 없고, 모바일 폭에서 가로로 넘치지 않는지.
 * ID 는 api 픽스처(.fixtures) 기준 — 자동차관리법 901766, 국토교통부 1613000.
 */
const PAGES = [
  "/",
  "/?tab=bill",
  "/date/2026-09-21",
  "/law/901766",
  "/law/901766?on=2024-03-01", // 현행이 아닌 버전
  "/law/901766/diff", // 비교표 전체 (쪽 나눔)
  "/law/901766/card",
  "/bills",
  "/bills?period=month",
  "/bills?period=month&page=2", // 쪽 나눔 — 넘어간 쪽은 빈 목록이어도 200
  "/bill/PRC_A2B6C0D1E2F3",
  "/bill/PRC_D5E9F3G4H6I7", // 제안이유 없음 → ai=null
  "/calendar",
  "/dept",
  "/dept/1613000",
  "/search",
  `/search?q=${encodeURIComponent("자동차")}`,
  `/search?q=${encodeURIComponent("자동차")}&tab=law`,
  `/search?q=${encodeURIComponent("법")}&tab=law&page=2`,
  "/keywords",
  "/login",
  "/about",
  "/terms",
  "/privacy",
];

/** 서버가 응답하는 파일 · 이미지. 브라우저로 그릴 필요는 없고 상태와 형식만 본다. */
const FILES: [string, string][] = [
  ["/sitemap.xml", "xml"],
  ["/robots.txt", "text/plain"],
  ["/api/og?type=law&id=901766", "image/png"],
  ["/api/card?type=law&id=901766", "image/png"],
];

for (const path of PAGES) {
  test(`page ${path}`, async ({ page }, info) => {
    const errors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(msg.text());
    });
    page.on("pageerror", (err) => errors.push(err.message));

    const res = await page.goto(path, { waitUntil: "networkidle" });
    expect(res?.status(), "HTTP 상태").toBe(200);
    await expect(page.locator("main")).toBeVisible();
    expect(errors, "콘솔 에러").toEqual([]);

    if (info.project.name === "mobile") {
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow, "가로 넘침(px)").toBeLessThanOrEqual(0);
    }
  });
}

test("데이터가 실제로 보인다", async ({ page }) => {
  await page.goto("/law/901766");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText("자동차관리법").first()).toBeVisible();

  await page.goto(`/search?q=${encodeURIComponent("자동차 관리법")}`);
  await expect(page.getByRole("tab", { name: /법령 3/ })).toBeVisible();
});

test("지난 버전 화면은 그 버전을 보여 주고 현행으로 가는 링크가 있다", async ({ page }) => {
  await page.goto("/law/901766?on=2024-03-01");
  await expect(page.getByText("보고 있는 버전")).toBeVisible();
  await expect(page.locator('a[href="/law/901766"]').first()).toBeAttached();
  // 검색엔진에는 버전 주소가 아니라 법령 하나로
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/law\/901766$/);
});

/** loading.tsx 를 두면 응답이 200 으로 먼저 나가 404 를 못 붙인다 — 스켈레톤은 NavPending 이 그린다. */
for (const path of ["/law/does-not-exist", "/bill/PRC_NOPE", "/dept/9999999", "/date/2026-13-45"]) {
  test(`없는 주소는 404 ${path}`, async ({ page }) => {
    const res = await page.goto(path);
    expect(res?.status()).toBe(404);
    await expect(page.getByRole("heading", { name: "페이지를 찾을 수 없어요" })).toBeVisible();
    await expect(page.locator('meta[name="robots"][content*="noindex"]').first()).toBeAttached();
  });
}

test("404 화면도 기기 테마를 따른다 — 이동해도 로고가 어긋나지 않는다", async ({ browser }) => {
  const context = await browser.newContext({ colorScheme: "dark", viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();
  await page.goto("/law/does-not-exist");
  await expect(page.getByRole("heading", { name: "페이지를 찾을 수 없어요" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-feed-view", "card");
  await page.getByRole("link", { name: "오늘의 법 보기" }).click();
  await page.waitForURL("/");
  await expect(page.locator('nav img[src*="logo-dark"]')).toBeVisible();
  await expect(page.locator('nav img[src*="logo-light"]')).toBeHidden();
  await context.close();
});

test("비교표는 접혀 있어도 HTML 에 있고 펼치면 보인다", async ({ page }) => {
  await page.goto("/law/901766");
  const after = page.getByText("개정 후", { exact: true }).first();
  await expect(after).toBeAttached();
  const toggle = page.getByRole("button", { name: /비교표 펼치기/ });
  if (await toggle.count()) {
    await expect(after).toBeHidden();
    await toggle.click();
  }
  await expect(after).toBeVisible();
});

test("화면마다 h1 하나 · 설명 · 대표 주소", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "뷰포트와 무관 — 한 번만");
  const descriptions = new Set<string>();
  const paths = ["/", "/bills", "/calendar", "/dept", "/date/2026-09-21", "/law/901766", "/bill/PRC_A2B6C0D1E2F3"];
  for (const path of paths) {
    await page.goto(path, { waitUntil: "networkidle" });
    await expect(page.locator("h1"), path).toHaveCount(1);
    await expect(page.locator('link[rel="canonical"]'), path).toHaveCount(1);
    descriptions.add((await page.locator('meta[name="description"]').first().getAttribute("content")) ?? "");
  }
  expect(descriptions.size).toBe(paths.length);
});

for (const [path, type] of FILES) {
  test(`file ${path}`, async ({ request }, info) => {
    test.skip(info.project.name !== "mobile", "뷰포트와 무관 — 한 번만");
    const res = await request.get(path);
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain(type);
  });
}
