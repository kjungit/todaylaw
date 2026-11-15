# 웹(Next.js) — Cloud Run 서비스 todaylaw-web 용 이미지.
#
#   NEXT_PUBLIC_* 값은 `next build` 때 코드에 박히므로 환경변수가 아니라 **빌드 인자**로 넣는다
#   (운영: ~/todaylaw-prod/deploy-web.sh 가 web.build-args 파일에서 읽어 --build-arg 로 넘긴다).
#   서버에서만 쓰는 값(REVALIDATE_SECRET)은 Cloud Run 환경변수로 준다.
#
#   로컬 확인:
#     docker build -t todaylaw-web --build-arg NEXT_PUBLIC_API_BASE=http://host.docker.internal:8000 web
#     docker run --rm -p 8080:8080 todaylaw-web
#
# sharp(JPEG 변환) 때문에 alpine(musl) 대신 glibc 기반 slim 을 쓴다.
FROM node:22-bookworm-slim AS base
ENV PNPM_HOME=/pnpm PATH=/pnpm:$PATH COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable && corepack prepare pnpm@9 --activate
WORKDIR /srv/web

# ── 의존성 레이어: lockfile 이 그대로면 캐시를 탄다
FROM base AS deps
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# ── 빌드
FROM base AS build
COPY --from=deps /srv/web/node_modules ./node_modules
COPY . .
# 운영 빌드 표시 — lib/env.ts 가 필수 NEXT_PUBLIC_* 누락을 빌드 실패로 바꾼다
ENV APP_ENV=prod NEXT_TELEMETRY_DISABLED=1
ARG NEXT_PUBLIC_API_BASE
ARG NEXT_PUBLIC_SITE_URL=https://todaylaw.site
ARG NEXT_PUBLIC_SITE_DOMAIN=todaylaw.site
ARG NEXT_PUBLIC_POLICY_EFFECTIVE=2026-11-10
ARG NEXT_PUBLIC_OPERATOR_NAME
ARG NEXT_PUBLIC_CONTACT_EMAIL=contact@todaylaw.site
ARG NEXT_PUBLIC_KAKAO_JS_KEY
ARG NEXT_PUBLIC_REACTIONS_ENABLED=true
ARG NEXT_PUBLIC_GA_ID
ENV NEXT_PUBLIC_API_BASE=$NEXT_PUBLIC_API_BASE \
    NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL \
    NEXT_PUBLIC_SITE_DOMAIN=$NEXT_PUBLIC_SITE_DOMAIN \
    NEXT_PUBLIC_POLICY_EFFECTIVE=$NEXT_PUBLIC_POLICY_EFFECTIVE \
    NEXT_PUBLIC_OPERATOR_NAME=$NEXT_PUBLIC_OPERATOR_NAME \
    NEXT_PUBLIC_CONTACT_EMAIL=$NEXT_PUBLIC_CONTACT_EMAIL \
    NEXT_PUBLIC_KAKAO_JS_KEY=$NEXT_PUBLIC_KAKAO_JS_KEY \
    NEXT_PUBLIC_REACTIONS_ENABLED=$NEXT_PUBLIC_REACTIONS_ENABLED \
    NEXT_PUBLIC_GA_ID=$NEXT_PUBLIC_GA_ID
RUN pnpm build

# ── 실행: standalone 서버 + 정적 파일 + public 만. 폰트는 outputFileTracingIncludes 로 standalone 에 들어 있다.
FROM node:22-bookworm-slim AS runner
ENV NODE_ENV=production PORT=8080 HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1
WORKDIR /srv/web
COPY --from=build --chown=node:node /srv/web/.next/standalone ./
COPY --from=build --chown=node:node /srv/web/.next/static ./.next/static
COPY --from=build --chown=node:node /srv/web/public ./public
USER node
EXPOSE 8080
CMD ["node", "server.js"]
