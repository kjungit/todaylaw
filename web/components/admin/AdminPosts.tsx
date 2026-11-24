"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Check, ExternalLink, Loader2, Send, X } from "lucide-react";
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

/** 채널별 본문 글자 수 상한 — 텔레그램 사진 캡션 1024 · 스레드 500 · 인스타 2200 */
const LIMITS: Record<string, number> = { telegram: 1024, threads: 500, instagram: 2200 };

function PostCard({
  item,
  channels,
  onPosted,
}: {
  item: AdminPostItem;
  channels: AdminPostsOut["channels"];
  onPosted: (posted: AdminPostItem["posted"]) => void;
}) {
  const [open, setOpen] = useState(false);
  // 창을 닫아도 고친 본문은 남긴다 — 다시 열면 이어서 고친다
  const [caption, setCaption] = useState(item.caption);
  const [note, setNote] = useState<string | null>(null);

  const pending = channels.filter((c) => !item.posted[c.name]);
  const edited = caption.trim() !== item.caption.trim();
  const bill = item.kind === "bill";

  return (
    <li className="flex gap-3 rounded-2xl border border-border p-3">
      {/* 카드 미리보기 — 그대로 올라가는 그림 */}
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="hidden w-[96px] shrink-0 overflow-hidden rounded-lg bg-sunken sm:block"
        title="게시 창 열기"
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- 동적 PNG */}
        <img src={item.image_url} alt="" className="aspect-[4/5] w-full object-cover" loading="lazy" />
      </button>

      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-muted">
          {bill ? (
            <span className="rounded-md bg-proposed/10 px-1.5 py-0.5 font-semibold text-proposed">발의</span>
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

        <div className="flex flex-wrap items-center gap-2 pt-1">
          {channels
            .filter((c) => item.posted[c.name])
            .map((c) => (
              <PostedChip key={c.name} label={c.label} at={item.posted[c.name]!} />
            ))}
          {pending.length > 0 ? (
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-text px-3.5 text-[13px] font-semibold text-bg hover:opacity-90"
            >
              <Send className="h-3.5 w-3.5" />
              게시하기{edited && <span className="font-normal opacity-70"> · 본문 수정됨</span>}
            </button>
          ) : (
            <span className="text-[12px] text-muted">모든 채널에 올라갔어요</span>
          )}
          {note && <span className="text-[12px] text-muted">{note}</span>}
        </div>
      </div>

      <PostComposer
        open={open}
        onOpenChange={setOpen}
        item={item}
        channels={channels}
        caption={caption}
        setCaption={setCaption}
        onDone={(posted, message) => {
          onPosted(posted);
          setNote(message);
        }}
      />
    </li>
  );
}

function PostedChip({ label, at }: { label: string; at: string }) {
  return (
    <span
      className="inline-flex h-9 items-center gap-1 rounded-xl bg-sunken px-3 text-[13px] font-semibold text-muted"
      title={new Date(at).toLocaleString("ko-KR")}
    >
      <Check className="h-3.5 w-3.5 text-point" /> {label}{" "}
      <span className="tnum">{new Date(at).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" })}</span>
    </span>
  );
}

/** 게시 창 — 카드 미리보기 · 본문 수정 · 채널 체크 → 올리기 */
function PostComposer({
  open,
  onOpenChange,
  item,
  channels,
  caption,
  setCaption,
  onDone,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  item: AdminPostItem;
  channels: AdminPostsOut["channels"];
  caption: string;
  setCaption: (v: string) => void;
  onDone: (posted: AdminPostItem["posted"], message: string) => void;
}) {
  const pending = channels.filter((c) => !item.posted[c.name]);
  const [picked, setPicked] = useState<Set<string>>(() => new Set(pending.map((c) => c.name)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 열 때마다 아직 안 올린 채널을 기본으로 체크한다
  useEffect(() => {
    if (open) {
      setPicked(new Set(channels.filter((c) => !item.posted[c.name]).map((c) => c.name)));
      setError(null);
    }
  }, [open, channels, item.posted]);

  const edited = caption.trim() !== item.caption.trim();
  const length = caption.trim().length;
  const chosen = channels.filter((c) => picked.has(c.name));
  // 텔레그램은 1024자를 넘으면 거부된다 · 스레드는 넘치면 끝을 줄여 올린다
  const over = chosen.filter((c) => edited && length > (LIMITS[c.name] ?? Infinity));
  const blocked = over.some((c) => c.name !== "threads");

  function toggle(name: string) {
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  }

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const out = await adminFetch<AdminPublishOut>(`/api/admin/posts/${encodeURIComponent(item.key)}/publish`, {
        method: "POST",
        body: JSON.stringify({ channels: chosen.map((c) => c.name), caption: edited ? caption : null }),
      });
      const failed = Object.entries(out.channels)
        .filter(([, ok]) => !ok)
        .map(([name]) => channels.find((c) => c.name === name)?.label ?? name);
      if (failed.length > 0) {
        onDone(out.posted, `일부 실패: ${failed.join(", ")}`);
        setError(`${failed.join(", ")} 실패 — 다시 올려 주세요. 나머지는 올라갔어요.`);
        return;
      }
      onDone(out.posted, STATUS_TEXT[out.status] ?? out.status);
      onOpenChange(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "요청이 실패했어요. 잠시 후 다시 시도해 주세요.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={(v) => !busy && onOpenChange(v)}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-scrim/40 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <Dialog.Content
          className="fixed inset-x-0 bottom-0 z-50 mx-auto flex max-h-[92dvh] max-w-[720px] flex-col gap-4 overflow-y-auto rounded-t-[20px] bg-bg p-4 pb-[max(16px,env(safe-area-inset-bottom))] sm:bottom-auto sm:top-1/2 sm:-translate-y-1/2 sm:rounded-[20px] sm:p-5"
          aria-describedby={undefined}
        >
          <div className="flex items-center justify-between">
            <Dialog.Title className="text-[18px] font-bold">게시하기</Dialog.Title>
            <Dialog.Close className="rounded-full p-1.5 text-muted hover:bg-sunken" aria-label="닫기" disabled={busy}>
              <X className="h-5 w-5" />
            </Dialog.Close>
          </div>

          <div className="flex flex-col gap-4 sm:flex-row">
            <a href={item.image_url} target="_blank" rel="noreferrer" title="카드 이미지 크게 보기" className="mx-auto w-[180px] shrink-0 sm:mx-0 sm:w-[220px]">
              {/* eslint-disable-next-line @next/next/no-img-element -- 동적 PNG */}
              <img src={item.image_url} alt="올라갈 카드 이미지" className="aspect-[4/5] w-full rounded-xl border border-border bg-sunken object-cover" />
              <span className="mt-1 block text-center text-[12px] text-muted">카드뉴스 · 함께 올라가요</span>
            </a>

            <div className="flex min-w-0 flex-1 flex-col gap-2">
              <div className="flex items-center justify-between">
                <label htmlFor={`caption-${item.key}`} className="text-[13px] font-bold">
                  본문
                </label>
                {edited && (
                  <button type="button" onClick={() => setCaption(item.caption)} className="text-[12px] text-muted underline-offset-2 hover:underline">
                    기본 문구로
                  </button>
                )}
              </div>
              <textarea
                id={`caption-${item.key}`}
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
                rows={11}
                className="min-h-[220px] w-full flex-1 rounded-xl border border-border bg-bg p-3 text-[14px] leading-relaxed"
              />
              <p className="text-[12px] text-muted">
                <span className="tnum">{length}자</span> · 텔레그램 1024 · 스레드 500 · 인스타 2200
                {!edited && " · 고치지 않으면 채널별 기본 문구(텔레그램은 굵은 제목)로 올라가요"}
              </p>
              {over.map((c) => (
                <p key={c.name} className="text-[12px] font-semibold text-red-600 dark:text-red-400">
                  {c.label} {LIMITS[c.name]}자 초과 — {c.name === "threads" ? "끝부분을 줄여 올려요" : "줄여야 올릴 수 있어요"}
                </p>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <p className="text-[13px] font-bold">올릴 채널</p>
            <div className="flex flex-wrap gap-2">
              {channels.map((c) => {
                const at = item.posted[c.name];
                if (at) return <PostedChip key={c.name} label={c.label} at={at} />;
                const on = picked.has(c.name);
                return (
                  <button
                    key={c.name}
                    type="button"
                    role="checkbox"
                    aria-checked={on}
                    onClick={() => toggle(c.name)}
                    className={`inline-flex h-9 items-center gap-1.5 rounded-xl border px-3 text-[13px] font-semibold ${
                      on ? "border-text bg-text text-bg" : "border-border text-muted hover:bg-sunken"
                    }`}
                  >
                    <span className={`flex h-4 w-4 items-center justify-center rounded border ${on ? "border-bg" : "border-border"}`}>
                      {on && <Check className="h-3 w-3" />}
                    </span>
                    {c.label}
                  </button>
                );
              })}
            </div>
          </div>

          {error && <p className="text-[13px] text-red-600 dark:text-red-400">{error}</p>}

          <div className="flex justify-end gap-2">
            <Dialog.Close className="h-10 rounded-xl border border-border px-4 text-[14px] font-semibold hover:bg-sunken" disabled={busy}>
              취소
            </Dialog.Close>
            <button
              type="button"
              onClick={submit}
              disabled={busy || chosen.length === 0 || blocked || length === 0}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-point px-4 text-[14px] font-bold text-on-point disabled:opacity-40"
            >
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              {chosen.length === 0 ? "채널을 골라 주세요" : `${chosen.map((c) => c.label).join(" · ")}에 올리기`}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
