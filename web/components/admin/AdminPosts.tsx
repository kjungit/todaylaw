"use client";

import { Check, ExternalLink, Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { ImpactTag, isCloseToLife } from "@/components/ImpactTag";
import { adminFetch } from "@/lib/admin";
import { todayIso } from "@/lib/format";
import type { AdminPostItem, AdminPostsOut, AdminPublishOut } from "@/lib/types";

import { AdminHeading } from "./AdminShell";

// law 그날 시행 법령 · bill 그날 발의 의안
type Kind = "law" | "bill";
// laws 법률만(법령 탭) · life 생활 밀접(생활·사업자 영향도) · all 전부
type Filter = "laws" | "life" | "all";

const KIND_LABEL: Record<Kind, string> = { law: "시행 법령", bill: "발의 법안" };
const DEFAULT_FILTER: Record<Kind, Filter> = { law: "laws", bill: "all" };

function matches(filter: Filter, item: AdminPostItem): boolean {
  if (filter === "all") return true;
  if (filter === "life") return isCloseToLife(item.impact);
  return item.law_type === "법률";
}

const STATUS_TEXT: Record<string, string> = {
  posted: "올렸어요",
  already_posted: "이미 올라가 있어요",
  failed: "실패했어요. 다시 눌러 주세요",
};

/** 관리자 게시 관리 — 날짜별 시행 법령·발의 의안을 보고 텔레그램·스레드·인스타에 채널별로 올린다. */
export function AdminPosts() {
  const [day, setDay] = useState(todayIso());
  const [kind, setKind] = useState<Kind>("law");
  const [data, setData] = useState<AdminPostsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("laws");

  const load = useCallback(async (target: string, which: Kind) => {
    setData(null);
    setError(null);
    try {
      setData(await adminFetch<AdminPostsOut>(`/api/admin/posts?day=${target}&kind=${which}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "목록을 불러오지 못했어요.");
    }
  }, []);

  useEffect(() => {
    void load(day, kind);
  }, [day, kind, load]);

  function switchKind(next: Kind) {
    if (next === kind) return;
    setKind(next);
    setFilter(DEFAULT_FILTER[next]);
  }

  // 올린 뒤 그 건의 상태만 바꾼다 — 목록 전체를 다시 받으면 편집 중인 캡션이 날아간다
  function patchItem(key: string, posted: AdminPostItem["posted"]) {
    setData((prev) =>
      prev ? { ...prev, items: prev.items.map((i) => (i.key === key ? { ...i, posted } : i)) } : prev,
    );
  }

  const items = data
    ? [...data.items]
        .filter((i) => matches(filter, i))
        .sort((a, b) => Number(b.law_type === "법률") - Number(a.law_type === "법률"))
    : [];
  const lawCount = data?.items.filter((i) => i.law_type === "법률").length ?? 0;
  const lifeCount = data?.items.filter((i) => isCloseToLife(i.impact)).length ?? 0;
  const filterBtn = (on: boolean) => `h-10 px-3 ${on ? "bg-text text-bg" : "text-muted hover:bg-sunken"}`;

  return (
    <div className="flex flex-col gap-4">
      <AdminHeading
        title="게시 관리"
        description="그날 시행된 법령이나 발의된 법안을 보고 채널별로 골라 올립니다. SNS 버튼은 토큰이 연결된 채널만 보여요"
      />
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex overflow-hidden rounded-xl border border-border text-[13px] font-semibold">
          {(Object.keys(KIND_LABEL) as Kind[]).map((k) => (
            <button key={k} type="button" onClick={() => switchKind(k)} className={filterBtn(kind === k)}>
              {KIND_LABEL[k]}
            </button>
          ))}
        </div>
        <input
          type="date"
          value={day}
          onChange={(e) => e.target.value && setDay(e.target.value)}
          className="h-10 rounded-xl border border-border bg-bg px-3 text-[14px] tnum"
          aria-label={kind === "bill" ? "발의일" : "시행일"}
        />
        <div className="flex overflow-hidden rounded-xl border border-border text-[13px] font-semibold">
          {kind === "law" && (
            <button type="button" onClick={() => setFilter("laws")} className={filterBtn(filter === "laws")}>
              법률만 {data && <span className="tnum">({lawCount})</span>}
            </button>
          )}
          <button
            type="button"
            onClick={() => setFilter("life")}
            title={
              kind === "law"
                ? "AI 영향도가 '생활' 또는 '사업자'인 것 — 시행령·규칙 포함"
                : "AI 영향도가 '생활' 또는 '사업자'인 법안"
            }
            className={filterBtn(filter === "life")}
          >
            생활 밀접만 {data && <span className="tnum">({lifeCount})</span>}
          </button>
          <button type="button" onClick={() => setFilter("all")} className={filterBtn(filter === "all")}>
            전부 {data && <span className="tnum">({data.items.length})</span>}
          </button>
        </div>
        {data && (
          <p className="ml-auto text-[12px] text-muted">
            채널: {data.channels.map((c) => c.label).join(" · ")}
          </p>
        )}
      </div>

      {error && <p className="text-[14px] text-muted">{error}</p>}
      {!data && !error && (
        <p className="flex items-center gap-2 text-[14px] text-muted">
          <Loader2 className="h-4 w-4 animate-spin" /> 불러오는 중
        </p>
      )}
      {data && items.length === 0 && <p className="text-[14px] text-muted">{emptyText(kind, filter, data.items.length)}</p>}

      <ul className="flex flex-col gap-3">
        {items.map((item) => (
          <PostCard key={item.key} item={item} channels={data?.channels ?? []} onPosted={(posted) => patchItem(item.key, posted)} />
        ))}
      </ul>
    </div>
  );
}

function emptyText(kind: Kind, filter: Filter, total: number): string {
  if (total === 0) return kind === "bill" ? "이날 발의된 법안이 없어요." : "이날 시행되는 법령이 없어요.";
  if (filter === "life") return "생활·사업자에 영향이 있다고 분류된 요약이 없어요. 영향도는 11월분 이후 요약(v5)에만 붙어요.";
  return "이날 시행되는 법률이 없어요. '전부'에서 시행령·규칙을 볼 수 있어요.";
}

function PostCard({
  item,
  channels,
  onPosted,
}: {
  item: AdminPostItem;
  channels: AdminPostsOut["channels"];
  onPosted: (posted: AdminPostItem["posted"]) => void;
}) {
  const [caption, setCaption] = useState(item.caption);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null); // 지금 올리는 채널 (또는 "all")
  const [note, setNote] = useState<string | null>(null);

  const pending = channels.filter((c) => !item.posted[c.name]);
  const edited = caption.trim() !== item.caption.trim();
  const bill = item.kind === "bill";

  async function send(names: string[], label: string) {
    setBusy(label);
    setNote(null);
    try {
      const out = await adminFetch<AdminPublishOut>(`/api/admin/posts/${encodeURIComponent(item.key)}/publish`, {
        method: "POST",
        body: JSON.stringify({ channels: names, caption: edited ? caption : null }),
      });
      onPosted(out.posted);
      const failed = Object.entries(out.channels)
        .filter(([, ok]) => !ok)
        .map(([name]) => channels.find((c) => c.name === name)?.label ?? name);
      setNote(
        failed.length > 0 && out.status === "posted"
          ? `일부 실패: ${failed.join(", ")} — 다시 눌러 주세요`
          : (STATUS_TEXT[out.status] ?? out.status),
      );
    } catch (e) {
      setNote(e instanceof Error ? e.message : "요청이 실패했어요. 잠시 후 다시 시도해 주세요.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <li className="flex gap-3 rounded-2xl border border-border p-3">
      {/* 카드 미리보기 — 텔레그램·스레드에 그대로 올라가는 그림 */}
      <a
        href={item.image_url}
        target="_blank"
        rel="noreferrer"
        className="hidden w-[96px] shrink-0 overflow-hidden rounded-lg bg-sunken sm:block"
        title="카드 이미지 크게 보기"
      >
        <img src={item.image_url} alt="" className="aspect-[4/5] w-full object-cover" loading="lazy" />
      </a>

      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-muted">
          {bill ? (
            <span className="rounded-md border border-point px-1.5 py-0.5 font-semibold text-point">법안</span>
          ) : (
            <span className={`rounded-md px-1.5 py-0.5 font-semibold ${item.law_type === "법률" ? "bg-point/10 text-point" : "bg-sunken"}`}>
              {item.law_type ?? "법령"}
            </span>
          )}
          <ImpactTag impact={item.impact} size={12} />
          {bill ? (
            <span>{[item.proposer, item.committee ?? "소관위 회부 전"].filter(Boolean).join(" · ")}</span>
          ) : (
            item.dept_name && <span>{item.dept_name}</span>
          )}
          <a href={item.url} target="_blank" rel="noreferrer" className="ml-auto inline-flex items-center gap-1 hover:underline">
            상세 <ExternalLink className="h-3 w-3" />
          </a>
        </div>
        <p className="text-[16px] font-bold leading-snug">{item.easy_name ?? item.official_name}</p>
        {item.easy_name && <p className="text-[13px] text-muted">{item.official_name}</p>}
        {item.one_liner && <p className="text-[14px] leading-relaxed">{item.one_liner}</p>}
        {!item.easy_name && bill && <p className="text-[13px] text-muted">AI 요약이 아직 없어요. 카드에는 정식명칭만 들어가요.</p>}

        <button
          type="button"
          onClick={() => setEditing((v) => !v)}
          className="self-start text-[12px] text-muted underline-offset-2 hover:underline"
        >
          {editing ? "캡션 닫기" : edited ? "캡션 수정됨 · 보기" : "캡션 보기·수정"}
        </button>
        {editing && (
          <div className="flex flex-col gap-1">
            <textarea
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              rows={7}
              className="w-full rounded-xl border border-border bg-bg p-2 text-[13px] leading-relaxed"
            />
            <div className="flex items-center gap-3 text-[12px] text-muted">
              <span className="tnum">{caption.length}자 · 스레드 500 · 인스타 2200</span>
              {edited && (
                <button type="button" onClick={() => setCaption(item.caption)} className="underline-offset-2 hover:underline">
                  기본 문구로
                </button>
              )}
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-1">
          {channels.map((c) => {
            const at = item.posted[c.name];
            if (at) {
              return (
                <span
                  key={c.name}
                  className="inline-flex h-9 items-center gap-1 rounded-xl bg-sunken px-3 text-[13px] font-semibold text-muted"
                  title={new Date(at).toLocaleString("ko-KR")}
                >
                  <Check className="h-3.5 w-3.5 text-point" /> {c.label}{" "}
                  <span className="tnum">{new Date(at).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" })}</span>
                </span>
              );
            }
            return (
              <button
                key={c.name}
                type="button"
                disabled={busy !== null}
                onClick={() => send([c.name], c.name)}
                className="inline-flex h-9 items-center gap-1 rounded-xl border border-border px-3 text-[13px] font-semibold hover:bg-sunken disabled:opacity-50"
              >
                {busy === c.name && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {c.label}에 올리기
              </button>
            );
          })}
          {pending.length > 1 && (
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => send(pending.map((c) => c.name), "all")}
              className="inline-flex h-9 items-center gap-1 rounded-xl bg-text px-3 text-[13px] font-semibold text-bg hover:opacity-90 disabled:opacity-50"
            >
              {busy === "all" && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              전부 올리기
            </button>
          )}
          {note && <span className="text-[12px] text-muted">{note}</span>}
        </div>
      </div>
    </li>
  );
}
