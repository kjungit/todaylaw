/**
 * 약관 · 개인정보 처리방침에 공통으로 들어가는 값. 근거는 .docs/10_정책.md.
 *
 * 세 값 모두 배포 빌드 인자로 넣는다 (~/todaylaw-prod/web.build-args). 비어 있으면 화면에 '초안' · '준비 중' 으로
 * 드러나 운영에 빈칸이 나간 것을 바로 알 수 있다.
 *   NEXT_PUBLIC_POLICY_EFFECTIVE   최초 시행일 (YYYY-MM-DD, 서비스 공개일) — 약관은 이 값을 그대로 쓴다
 *   NEXT_PUBLIC_OPERATOR_NAME      운영자 = 개인정보 보호책임자 성명 (법정 필수)
 *   NEXT_PUBLIC_CONTACT_EMAIL      문의·보호책임자 연락처 (법정 필수)
 *
 * 개정은 문서별로 코드에 남긴다 — 개정 시행일은 바뀐 문구와 같은 커밋에 있어야 하고, env 하나를 공유하면
 * 한 문서만 고쳐도 다른 문서의 시행일까지 바뀐다. 개정하면 *_EFFECTIVE 를 새 날짜로, 이전 날짜와 요지를
 * *_HISTORY 맨 앞에 넣는다.
 */
export type PolicyRevision = { date: string; note: string };

export const POLICY_EFFECTIVE: string | null = process.env.NEXT_PUBLIC_POLICY_EFFECTIVE || null;

/** 약관 — 아직 개정 없음. */
export const TERMS_EFFECTIVE: string | null = POLICY_EFFECTIVE;
export const TERMS_HISTORY: PolicyRevision[] = [];

/** 개인정보 처리방침. */
export const PRIVACY_EFFECTIVE = "2026-11-18";
export const PRIVACY_HISTORY: PolicyRevision[] = [
  { date: POLICY_EFFECTIVE ?? "2026-11-10", note: "최초 시행" },
];

export const OPERATOR = process.env.NEXT_PUBLIC_OPERATOR_NAME || "오늘의 법 운영자";

export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL || null;
