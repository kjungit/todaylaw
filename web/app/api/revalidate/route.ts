import { timingSafeEqual } from "node:crypto";

import { revalidateTag } from "next/cache";

import { API_CACHE_TAG } from "@/lib/api";

/**
 * On-Demand Revalidation (.docs/09 5절).
 *
 *   POST /api/revalidate   header: x-revalidate-secret: {REVALIDATE_SECRET}
 *
 * 수집 배치가 끝나면 호출한다. 안 하면 ISR 1시간만큼 늦게 반영된다 — 하루 1회 갱신이라
 * 치명적이진 않지만, 아침 배치 직후 바로 보이는 게 자연스럽다.
 * 시크릿이 설정되지 않은 환경에서는 항상 거부한다.
 */
export async function POST(request: Request) {
  const expected = process.env.REVALIDATE_SECRET;
  const given = request.headers.get("x-revalidate-secret");
  if (!expected || !given || !sameSecret(given, expected)) {
    return Response.json({ revalidated: false }, { status: 401 });
  }
  revalidateTag(API_CACHE_TAG);
  return Response.json({ revalidated: true, tag: API_CACHE_TAG, at: new Date().toISOString() });
}

/** 길이가 다르면 바로 거짓, 같으면 시간 차 없이 비교한다. */
function sameSecret(a: string, b: string): boolean {
  const x = Buffer.from(a);
  const y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}
