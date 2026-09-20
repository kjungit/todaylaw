import type { NextConfig } from "next";

const config: NextConfig = {
  // 데이터가 하루 1~2회만 바뀌므로 ISR 캐시 적중률이 매우 높다.
  // 개별 페이지에서 `export const revalidate = 3600` 으로 재검증 주기를 건다.
  reactStrictMode: true,
};

export default config;
