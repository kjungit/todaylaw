"use client";

import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { adminFetch } from "@/lib/admin";
import type { AdminSocialStatus } from "@/lib/types";

import { AdminHeading } from "./AdminShell";

const CONNECT_CMD: Record<string, string> = {
  threads: "social_auth threads --login",
  instagram: "social_auth instagram --login   (또는 --token-file)",
};

/** SNS 연결 — 스레드·인스타 토큰 상태(만료일)와 연결 해제. 연결은 터미널(social_auth)에서 한다. */
export function Social() {
  const [rows, setRows] = useState<AdminSocialStatus[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await adminFetch<AdminSocialStatus[]>("/api/admin/social"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "불러오지 못했어요.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function disconnect(provider: string, label: string) {
    if (!window.confirm(`${label} 연결을 해제할까요? 그 채널엔 더 올리지 않고, 다시 연결하려면 터미널에서 토큰을 다시 발급해야 해요.`)) return;
    setBusy(provider);
    try {
      await adminFetch(`/api/admin/social/${provider}`, { method: "DELETE" });
      await load();
    } catch (e) {
      window.alert(e instanceof Error ? e.message : "실패했어요.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <AdminHeading title="SNS 연결" description="토큰은 60일짜리. 만료 20일 전부터 아침 배치가 자동 갱신합니다" />
      {error && <p className="text-[14px] text-muted">{error}</p>}
      {!rows && !error && (
        <p className="flex items-center gap-2 text-[14px] text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> 불러오는 중
        </p>
      )}
      {rows && (
        <div className="grid gap-3 md:grid-cols-2">
          {rows.map((r) => {
            const expiring = r.days_left != null && r.days_left <= 20;
            return (
              <div key={r.provider} className="flex flex-col gap-2 rounded-2xl border border-border p-4">
                <div className="flex items-center gap-2">
                  {r.connected ? (
                    <CheckCircle2 className="h-4 w-4 text-point" />
                  ) : (
                    <XCircle className="h-4 w-4 text-muted" />
                  )}
                  <span className="text-[16px] font-bold">{r.label}</span>
                  <span className="ml-auto text-[12px] text-muted">{r.connected ? "연결됨" : "연결 안 됨"}</span>
                </div>
                {r.connected ? (
                  <dl className="grid grid-cols-[72px_1fr] gap-y-1 text-[13px]">
                    <dt className="text-muted">계정 ID</dt>
                    <dd className="tnum truncate">{r.user_id}</dd>
                    <dt className="text-muted">만료</dt>
                    <dd className={`tnum ${expiring ? "font-semibold text-discarded" : ""}`}>
                      {r.expires_at ? `${r.expires_at.slice(0, 10)} (${r.days_left}일 남음)` : "알 수 없음"}
                      {expiring && " — 갱신 실패 시 다시 발급"}
                    </dd>
                    <dt className="text-muted">갱신</dt>
                    <dd className="tnum">{r.updated_at ? r.updated_at.slice(0, 10) : "-"}</dd>
                  </dl>
                ) : (
                  <p className="text-[13px] text-muted">
                    연결하면 게시 관리에 [{r.label}에 올리기] 버튼이 생겨요. 절차는 .docs/12 {r.provider === "threads" ? "B" : "C"}절.
                  </p>
                )}
                <pre className="overflow-x-auto rounded-xl bg-sunken p-2.5 text-[12px] leading-relaxed">
                  {`cd api && DATABASE_URL="$(cat ~/todaylaw-prod/db-session-url.txt)" \\\n  uv run python -m app.tools.${CONNECT_CMD[r.provider]}`}
                </pre>
                {r.connected && (
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() => void disconnect(r.provider, r.label)}
                    className="self-start text-[12px] text-discarded underline-offset-2 hover:underline disabled:opacity-50"
                  >
                    {busy === r.provider ? "해제 중…" : "연결 해제"}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}
