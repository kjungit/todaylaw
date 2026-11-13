"use client";

import { AlertTriangle, CheckCircle2, Loader2, RefreshCw, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { CHANNEL_LABEL, adminFetch, stamp } from "@/lib/admin";
import type { AdminOverview, AdminRun } from "@/lib/types";

import { AdminHeading } from "./AdminShell";

const STATUS: Record<string, { label: string; cls: string; Icon: typeof CheckCircle2 }> = {
  success: { label: "성공", cls: "text-point", Icon: CheckCircle2 },
  partial: { label: "일부 실패", cls: "text-amber-600 dark:text-amber-400", Icon: AlertTriangle },
  failed: { label: "실패", cls: "text-discarded", Icon: XCircle },
  running: { label: "실행 중", cls: "text-muted", Icon: Loader2 },
};

/** 운영 현황 — 마지막 배치, 오늘 건수, 미해결 실패, DB 용량. */
export function Overview() {
  const [data, setData] = useState<AdminOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setData(await adminFetch<AdminOverview>("/api/admin/overview"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "불러오지 못했어요.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const dbPct =
    data?.db_size_mb != null && data.db_size_limit_mb > 0
      ? Math.round((data.db_size_mb / data.db_size_limit_mb) * 100)
      : null;

  return (
    <>
      <AdminHeading
        title="운영 현황"
        description={data ? `${stamp(data.now)} 기준 · ${data.env.app_env} · 데이터 ${data.env.data_source} · AI ${data.env.ai_provider} · 텔레그램 ${data.env.telegram_mode}` : undefined}
        right={
          <button
            type="button"
            onClick={() => void load()}
            disabled={busy}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border px-3 text-[13px] font-semibold hover:bg-sunken disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} /> 새로고침
          </button>
        }
      />
      {error && <p className="text-[14px] text-muted">{error}</p>}
      {!data && !error && (
        <p className="flex items-center gap-2 text-[14px] text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> 불러오는 중
        </p>
      )}
      {data && (
        <div className="flex flex-col gap-6">
          {data.stale && (
            <div className="flex items-start gap-2 rounded-2xl border border-discarded/40 bg-discarded/5 p-4 text-[14px]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-discarded" />
              <p>
                <b>36시간 넘게 성공한 수집이 없어요.</b> 사이트가 어제 데이터를 계속 보여주고 있을 수 있습니다. Cloud Run Job
                실행 기록과 아래 실패 메시지를 확인하세요.
              </p>
            </div>
          )}

          <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label={`오늘 시행 (${data.today.day.slice(5).replace("-", "/")})`} value={`${data.today.laws}건`} sub={`AI 요약 ${data.today.laws_summarized}건`} />
            <Stat
              label="오늘 게시"
              value={`${data.today.posted.telegram ?? 0}건`}
              sub={Object.entries(data.today.posted)
                .map(([k, v]) => `${CHANNEL_LABEL[k] ?? k} ${v}`)
                .join(" · ") || "아직 없음"}
            />
            <Stat
              label="미해결 실패"
              value={`${data.failures_unresolved}건`}
              sub={data.failures_unresolved ? "아래 목록" : "없음"}
              tone={data.failures_unresolved ? "warn" : undefined}
            />
            <Stat
              label="DB 용량"
              value={data.db_size_mb != null ? `${data.db_size_mb}MB` : "-"}
              sub={dbPct != null ? `${dbPct}% / ${data.db_size_limit_mb}MB` : `한도 ${data.db_size_limit_mb}MB`}
              tone={dbPct != null && dbPct >= 80 ? "warn" : undefined}
            />
          </section>

          <section>
            <h2 className="mb-2 text-[15px] font-bold">잡별 마지막 실행</h2>
            <RunTable runs={data.latest} />
          </section>

          {data.failures.length > 0 && (
            <section>
              <h2 className="mb-2 text-[15px] font-bold">미해결 실패 <span className="text-muted">{data.failures_unresolved}</span></h2>
              <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border">
                {data.failures.map((f) => (
                  <li key={f.id} className="flex flex-col gap-0.5 px-4 py-3 text-[13px]">
                    <div className="flex flex-wrap gap-x-2 text-muted">
                      <span className="tnum">{stamp(f.created_at)}</span>
                      <span>{f.source}</span>
                      {f.source_id && <span className="tnum">{f.source_id}</span>}
                      {f.error_type && <span>{f.error_type}</span>}
                    </div>
                    {f.error_message && <p className="break-all">{f.error_message}</p>}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section>
            <h2 className="mb-2 text-[15px] font-bold">최근 실행 10건</h2>
            <RunTable runs={data.recent} compact />
          </section>

          <p className="text-[12px] text-muted">
            오늘 시행분을 올리려면 <Link href="/admin/posts" className="underline">게시 관리</Link>, 자동 게시 방식은{" "}
            <Link href="/admin/settings" className="underline">운영 설정</Link>.
          </p>
        </div>
      )}
    </>
  );
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "warn" }) {
  return (
    <div className={`rounded-2xl border p-4 ${tone === "warn" ? "border-discarded/40 bg-discarded/5" : "border-border"}`}>
      <p className="text-[12px] text-muted">{label}</p>
      <p className="tnum mt-1 text-[22px] font-bold leading-none">{value}</p>
      {sub && <p className="mt-1.5 truncate text-[12px] text-muted">{sub}</p>}
    </div>
  );
}

function RunTable({ runs, compact = false }: { runs: AdminRun[]; compact?: boolean }) {
  if (runs.length === 0) return <p className="text-[13px] text-muted">기록이 없어요.</p>;
  return (
    <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border">
      {runs.map((r, i) => {
        const s = STATUS[r.status] ?? STATUS.running;
        return (
          <li key={`${r.job_name}-${r.started_at}-${i}`} className="flex flex-col gap-1 px-4 py-3 text-[13px]">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className={`inline-flex items-center gap-1 font-semibold ${s.cls}`}>
                <s.Icon className={`h-3.5 w-3.5 ${r.status === "running" ? "animate-spin" : ""}`} /> {s.label}
              </span>
              <span className="font-semibold">{r.label}</span>
              <span className="tnum text-muted">{stamp(r.started_at)}</span>
              <span className="tnum text-muted">수집 {r.fetched} · 반영 {r.upserted} · 실패 {r.failed}</span>
            </div>
            {!compact && r.notes.length > 0 && (
              <ul className="text-muted">
                {r.notes.map((n, j) => (
                  <li key={j}>· {n}</li>
                ))}
              </ul>
            )}
            {r.error_message && <p className="break-all text-discarded">{r.error_message}</p>}
          </li>
        );
      })}
    </ul>
  );
}
