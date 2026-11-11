/**
 * 운영 빌드에서 빠뜨리면 안 되는 NEXT_PUBLIC_* 값.
 *
 * 이 값들은 빌드 시점에 코드에 박히고, 서버 fetch 실패는 apiSafe 가 삼키기 때문에
 * 비어 있어도 빌드는 "성공"하고 화면은 빈 사이트로 멀쩡히 뜬다. Vercel 의 Production
 * 빌드에서만 즉시 실패시켜 그 실수를 막는다. Preview·로컬·CI 는 기본값으로 돈다.
 */
export function requireProdEnv(name: string, fallback: string): string {
  const value = process.env[name];
  if (value) return value;
  if (process.env.VERCEL_ENV === "production") {
    throw new Error(`${name} 이 비어 있습니다. Vercel Production 환경변수에 넣고 다시 배포하세요.`);
  }
  return fallback;
}
