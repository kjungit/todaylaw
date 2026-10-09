/**
 * 약관 · 개인정보 처리방침에 공통으로 들어가는 값. 근거는 docs/10_정책.md.
 *
 * POLICY_EFFECTIVE 가 null 이면 두 문서는 '초안'으로 표시된다.
 * 로그인을 공개하는 날 날짜를 넣고, 이후 개정하면 이전 버전을 POLICY_HISTORY 에 남긴다.
 */
export const POLICY_EFFECTIVE: string | null = null;

export const POLICY_HISTORY: { date: string; note: string }[] = [];

export const OPERATOR = process.env.NEXT_PUBLIC_OPERATOR_NAME || "오늘의 법 운영자";

export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL || null;

/** 장기 미사용 계정 파기 기준 (마지막 로그인 후). */
export const INACTIVE_DAYS = 365;
