"use client";

import { ExternalLink, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { CHANNEL_LABEL, adminFetch, stamp } from "@/lib/admin";
import type { AdminHistoryItem } from "@/lib/types";

import { AdminHeading } from "./AdminShell";

const CHANNELS = ["", "telegram", "threads", "instagram"];

/** 게시 이력 — 채널별로 언제 뭐가 나갔는지, 최신순. */
export function History() {
  const [channel, setChannel] = useState("");
  const [rows, setRows] = useState<AdminHistoryItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setRows(null);
    setError(null);
    const q = channel ? `?channel=${channel}&limit=200` : "?limit=200";
    adminFetch<AdminHistoryItem[]>(`/api/admin/history${q}`)
      .then(setRows)
      .catch((e) => setError(e instanceof Error ? e.message : "불러오지 못했어요."));
  }, [channel]);

  return (
    <>
      <AdminHeading
        title="게시 이력"
        description="텔레그램 DM 버튼·자동 게시·게시 관리에서 나간 것 전부"
        right={
          <div className="flex overflow-hidden rounded-xl border border-border text-[13px] font-semibold">
            {CHANNELS.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setChannel(c)}
                className={`h-9 px-3 ${channel === c ? "bg-text text-bg" : "text-muted hover:bg-sunken"}`}
              >
                {c ? CHANNEL_LABEL[c] : "전체"}
              </button>
            ))}
          </div>
        }
      />
      {error && <p className="text-[14px] text-muted">{error}</p>}
      {!rows && !error && (
        <p className="flex items-center gap-2 text-[14px] text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> 불러오는 중
        </p>
      )}
      {rows && rows.length === 0 && <p className="text-[14px] text-muted">아직 게시한 것이 없어요.</p>}
      {rows && rows.length > 0 && (
        <ul className="flex flex-col divide-y divide-border rounded-2xl border border-border">
          {rows.map((r) => (
            <li key={`${r.key}-${r.channel}`} className="flex items-center gap-3 px-4 py-2.5 text-[13px]">
              <span className="tnum w-[88px] shrink-0 text-muted">{stamp(r.posted_at)}</span>
              <span className="w-[64px] shrink-0 font-semibold">{CHANNEL_LABEL[r.channel] ?? r.channel}</span>
              <span
                className={`hidden shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-semibold sm:inline ${
                  r.kind !== "law" ? "border border-point text-point" : r.law_type === "법률" ? "bg-point/10 text-point" : "bg-sunken text-muted"
                }`}
              >
                {r.kind === "vote" ? "표결" : r.kind === "bill" ? "법안" : (r.law_type ?? "법령")}
              </span>
              <a href={r.url} target="_blank" rel="noreferrer" className="min-w-0 flex-1 truncate hover:underline">
                {r.official_name}
              </a>
              <span className="tnum hidden shrink-0 text-muted md:inline">
                {r.kind === "vote" ? "표결" : r.kind === "bill" ? "발의" : "시행"} {r.effective_date.slice(5).replace("-", "/")}
              </span>
              <a href={r.url} target="_blank" rel="noreferrer" className="shrink-0 text-muted" aria-label="상세">
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
