/**
 * 약관 · 개인정보 처리방침에 공통으로 들어가는 값. 근거는 .docs/10_정책.md.
 *
 * 세 값 모두 배포 env 로 넣는다 (Vercel). 비어 있으면 화면에 '초안' · '준비 중' 으로 드러나
 * 운영에 빈칸이 나간 것을 바로 알 수 있다.
 *   NEXT_PUBLIC_POLICY_EFFECTIVE   시행일 (YYYY-MM-DD, 서비스 공개일)
 *   NEXT_PUBLIC_OPERATOR_NAME      운영자 = 개인정보 보호책임자 성명 (법정 필수)
 *   NEXT_PUBLIC_CONTACT_EMAIL      문의·보호책임자 연락처 (법정 필수)
 * 개정할 때는 이전 시행일과 요지를 POLICY_HISTORY 에 남긴다.
 */
export const POLICY_EFFECTIVE: string | null = process.env.NEXT_PUBLIC_POLICY_EFFECTIVE || null;

export const POLICY_HISTORY: { date: string; note: string }[] = [];

export const OPERATOR = process.env.NEXT_PUBLIC_OPERATOR_NAME || "오늘의 법 운영자";

export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL || null;
