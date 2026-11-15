/**
 * 운영 빌드에서 빠뜨리면 안 되는 NEXT_PUBLIC_* 값.
 *
 * 이 값들은 빌드 시점에 코드에 박히고, 서버 fetch 실패는 apiSafe 가 삼키기 때문에
 * 비어 있어도 빌드는 "성공"하고 화면은 빈 사이트로 멀쩡히 뜬다. 운영 빌드(Docker 이미지의
 * APP_ENV=prod, 또는 Vercel Production)에서만 즉시 실패시켜 그 실수를 막는다. 로컬·CI 는 기본값으로 돈다.
 *
 * ⚠️ 호출하는 쪽이 `process.env.NEXT_PUBLIC_X` 를 **리터럴로** 읽어 `value` 로 넘겨야 한다.
 * Next 는 그 리터럴 형태만 브라우저 번들에 인라인한다 — `process.env[name]` 처럼 변수로 읽으면
 * 서버에서는 되는데 브라우저에서는 undefined 라, 운영에서 클라이언트 fetch 가 localhost 로 간다
 * (실제로 그랬다: 2026-11-12 첫 릴리스에서 로그인·반응이 전부 막힘).
 */
export function requireProdEnv(name: string, value: string | undefined, fallback: string): string {
  if (value) return value;
  if (process.env.APP_ENV === "prod" || process.env.VERCEL_ENV === "production") {
    throw new Error(`${name} 이 비어 있습니다. 운영 빌드 인자(web.build-args)에 넣고 다시 빌드하세요.`);
  }
  return fallback;
}
