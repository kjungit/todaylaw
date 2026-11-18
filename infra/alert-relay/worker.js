/**
 * GCP Cloud Monitoring 알림 → 관리자 텔레그램 DM 중계.
 *
 * GCP 는 텔레그램 알림 채널이 없어서, 웹훅(basic auth) 채널이 이 Worker 로 보내고
 * Worker 가 한국어 메시지로 바꿔 배치 보고와 같은 관리자 DM 에 보낸다.
 * 사이트 프록시(todaylaw-edge)와 분리 — 알림 쪽 오류가 사이트에 번지지 않게.
 *
 * 비밀값 (wrangler secret put):
 *   RELAY_USER · RELAY_PASSWORD   GCP 웹훅 채널의 basic auth 와 같은 값
 *   TELEGRAM_BOT_TOKEN            배치 보고와 같은 봇
 *   TELEGRAM_CHAT_ID              관리자 DM (TELEGRAM_ADMIN_CHAT_ID 와 같은 값)
 * 배포·설정: infra/alert-relay/README.md
 */

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("method not allowed", { status: 405 });
    if (!authorized(request.headers.get("authorization"), env)) {
      return new Response("unauthorized", { status: 401, headers: { "www-authenticate": "Basic" } });
    }

    let payload;
    try {
      payload = await request.json();
    } catch {
      return new Response("bad json", { status: 400 });
    }

    const text = format(payload);
    const res = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        chat_id: env.TELEGRAM_CHAT_ID,
        text,
        parse_mode: "HTML",
        disable_web_page_preview: true,
      }),
    });
    if (!res.ok) {
      // 토큰은 로그에 남기지 않는다 — 상태와 텔레그램 설명만
      console.error("telegram send failed", res.status, (await res.text()).slice(0, 300));
      return new Response("telegram failed", { status: 502 }); // GCP 가 재시도한다
    }
    return new Response("ok");
  },
};

function authorized(header, env) {
  if (!header || !header.startsWith("Basic ") || !env.RELAY_USER || !env.RELAY_PASSWORD) return false;
  let decoded;
  try {
    decoded = atob(header.slice(6));
  } catch {
    return false;
  }
  return timingSafeEqual(decoded, `${env.RELAY_USER}:${env.RELAY_PASSWORD}`);
}

function timingSafeEqual(a, b) {
  const x = new TextEncoder().encode(a);
  const y = new TextEncoder().encode(b);
  if (x.length !== y.length) return false;
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

/** GCP 웹훅 페이로드(version 1.2) → 텔레그램 HTML. 모르는 모양이면 원문 일부라도 보낸다. */
export function format(payload) {
  const inc = payload?.incident;
  if (!inc) return `ℹ️ 모니터링 알림 (형식 모름)\n<code>${e(JSON.stringify(payload).slice(0, 800))}</code>`;

  const closed = inc.state === "closed";
  const head = closed ? "✅ 복구" : "🚨 장애";
  const lines = [`${head} · <b>${e(inc.policy_name ?? "알림")}</b>`];

  const doc = inc.documentation?.content;
  if (!closed && doc) lines.push(e(doc));
  if (inc.condition_name) lines.push(`조건: ${e(inc.condition_name)}`);
  if (!closed && inc.observed_value != null) {
    lines.push(`값: ${e(String(inc.observed_value))}${inc.threshold_value != null ? ` (기준 ${e(String(inc.threshold_value))})` : ""}`);
  }
  if (inc.resource_display_name) lines.push(`대상: ${e(inc.resource_display_name)}`);
  if (inc.started_at) lines.push(`시작: ${kst(inc.started_at)}`);
  if (closed && inc.ended_at && inc.started_at) lines.push(`지속: ${duration(inc.ended_at - inc.started_at)}`);
  if (inc.url) lines.push(`<a href="${e(inc.url)}">GCP 에서 보기</a>`);
  return lines.join("\n");
}

function e(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function kst(epochSeconds) {
  return new Date(epochSeconds * 1000).toLocaleString("ko-KR", { timeZone: "Asia/Seoul", hour12: false });
}

function duration(seconds) {
  const m = Math.round(seconds / 60);
  return m < 60 ? `${m}분` : `${Math.floor(m / 60)}시간 ${m % 60}분`;
}
