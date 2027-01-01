"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Check, ChevronLeft, ChevronRight, ExternalLink, ListPlus, Loader2, Send, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { ImpactTag, isCloseToLife } from "@/components/ImpactTag";
import { adminFetch } from "@/lib/admin";
import { AI_SINCE } from "@/lib/bill-progress";
import { formatMonthDay, todayIso } from "@/lib/format";
import type { AdminPostItem, AdminPostsOut, AdminPublishOut, AdminQueueOut } from "@/lib/types";

import { AdminHeading } from "./AdminShell";

// law 그날 시행 법령 · bill 그날 발의 의안 · vote 그날 본회의 표결
type Kind = "law" | "bill" | "vote";
// laws 법률만(법령 탭) · life 생활 밀접(생활·사업자 영향도) · all 전부
type Filter = "laws" | "life" | "all";

const KIND_LABEL: Record<Kind, string> = { law: "시행 법령", bill: "발의 법안", vote: "본회의 표결" };
const DAY_LABEL: Record<Kind, string> = { law: "시행일", bill: "발의일", vote: "표결일" };
const DEFAULT_FILTER: Record<Kind, Filter> = { law: "laws", bill: "all", vote: "all" };

function matches(filter: Filter, item: AdminPostItem): boolean {
  if (filter === "all") return true;
  if (filter === "life") return isCloseToLife(item.impact);
  return item.law_type === "법률";
}

type PostState = Pick<AdminPostItem, "posted" | "pending">;
type Channel = AdminPostsOut["channels"][number];
// 게시 창에서 채널마다 지금 어디까지 왔는지
type Step = "wait" | "busy" | "done" | "fail" | "skip" | "unknown";

const STEP_TEXT: Record<Step, string> = {
  wait: "대기",
  busy: "올리는 중",
  done: "올렸어요",
  fail: "실패",
  skip: "건너뜀",
  unknown: "확인 필요",
};

/** 올릴 목록을 바꾸는 손잡이 — 담은 내용은 서버에 저장돼 새로고침해도 남는다. */
interface Queue {
  save: (item: AdminPostItem, body: { caption: string | null; channels: string[]; album: boolean }) => Promise<void>;
  remove: (key: string) => Promise<void>;
}

const message = (e: unknown, fallback: string) => (e instanceof Error ? e.message : fallback);

/** 아직 손대지 않은 채널 — 나갔거나(posted) 올리는 중·확인 필요(pending)인 건 뺀다. */
function openChannels(item: AdminPostItem, channels: Channel[]): Channel[] {
  return channels.filter((c) => !item.posted[c.name] && !(c.name in item.pending));
}

/**
 * 한 건을 고른 채널에 차례로 올린다. 채널마다 요청을 따로 보낸다 — 어디까지 올라갔는지 보이고, 요청 하나가 짧아진다.
 * 응답을 못 받았으면 "lost" — 서버에서는 올라갔을 수 있어 실패라고 단정하지 않고 거기서 멈춘다.
 */
async function publishTo(
  item: AdminPostItem,
  targets: Channel[],
  body: { caption: string | null; album: boolean },
  onSteps: (steps: Record<string, Step>) => void,
  onChange: (state: PostState) => void,
): Promise<"done" | "failed" | "lost"> {
  const state: Record<string, Step> = Object.fromEntries(targets.map((c) => [c.name, "wait" as Step]));
  const mark = (name: string, step: Step) => {
    state[name] = step;
    onSteps({ ...state });
  };
  for (const [i, channel] of targets.entries()) {
    mark(channel.name, "busy");
    try {
      const out = await adminFetch<AdminPublishOut>(`/api/admin/posts/${encodeURIComponent(item.key)}/publish`, {
        method: "POST",
        body: JSON.stringify({ channels: [channel.name], ...body }),
      });
      onChange({ posted: out.posted, pending: out.pending });
      const step: Step = out.posted[channel.name] ? "done" : channel.name in out.pending ? "unknown" : "fail";
      mark(channel.name, step);
      // 텔레그램이 먼저다 — 실패하면 나머지는 올리지 않는다(고쳐서 다 같이 다시)
      if (channel.name === "telegram" && step === "fail") {
        targets.slice(i + 1).forEach((c) => mark(c.name, "skip"));
        break;
      }
    } catch {
      mark(channel.name, "unknown");
      targets.slice(i + 1).forEach((c) => mark(c.name, "skip"));
      return "lost";
    }
  }
  return Object.values(state).every((step) => step === "done") ? "done" : "failed";
}

/** 올리는 동안 탭 닫기 · 새로고침 · 다른 사이트로 이동을 브라우저가 한 번 더 묻게 */
function useLeaveWarning(busy: boolean) {
  useEffect(() => {
    if (!busy) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [busy]);
}

/** 관리자 게시 관리 — 날짜별 시행 법령·발의 의안·본회의 표결을 보고 텔레그램·스레드·인스타에 채널별로 올린다. */
export function AdminPosts() {
  // null 이면 서버가 고른 날 — 본회의는 가끔 열려서 표결 탭은 가장 최근 표결일로 연다
  const [day, setDay] = useState<string | null>(todayIso());
  const [kind, setKind] = useState<Kind>("law");
  const [data, setData] = useState<AdminPostsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("laws");
  const [queue, setQueue] = useState<AdminQueueOut | null>(null);

  const load = useCallback(async (target: string | null, which: Kind) => {
    setData(null);
    setError(null);
    try {
      setData(await adminFetch<AdminPostsOut>(`/api/admin/posts?kind=${which}${target ? `&day=${target}` : ""}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "목록을 불러오지 못했어요.");
    }
  }, []);

  useEffect(() => {
    void load(day, kind);
  }, [day, kind, load]);

  const loadQueue = useCallback(async () => {
    const next = await adminFetch<AdminQueueOut>("/api/admin/queue");
    setQueue(next);
    // 올리고 난 상태(올라감 · 확인 필요)를 보고 있는 목록에도 맞춘다
    const byKey = new Map(next.items.map((i) => [i.key, i]));
    setData((prev) =>
      prev
        ? { ...prev, items: prev.items.map((i) => { const q = byKey.get(i.key); return q ? { ...i, posted: q.posted, pending: q.pending } : i; }) }
        : prev,
    );
  }, []);

  useEffect(() => {
    loadQueue().catch((e) => setError(message(e, "올릴 목록을 불러오지 못했어요.")));
  }, [loadQueue]);

  const queueOps: Queue = {
    async save(item, body) {
      const saved = await adminFetch<AdminPostItem>(`/api/admin/queue/${encodeURIComponent(item.key)}`, {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setQueue((prev) => {
        if (!prev) return prev;
        const has = prev.items.some((i) => i.key === saved.key);
        return { ...prev, items: has ? prev.items.map((i) => (i.key === saved.key ? saved : i)) : [...prev.items, saved] };
      });
    },
    async remove(key) {
      await adminFetch(`/api/admin/queue/${encodeURIComponent(key)}`, { method: "DELETE" });
      setQueue((prev) => (prev ? { ...prev, items: prev.items.filter((i) => i.key !== key) } : prev));
    },
  };

  function switchKind(next: Kind) {
    if (next === kind) return;
    setKind(next);
    setFilter(DEFAULT_FILTER[next]);
    // 표결일과 오늘은 따로 논다 — 표결 탭을 드나들 때 날짜를 새로 잡는다
    if (next === "vote") setDay(null);
    else if (kind === "vote") setDay(todayIso());
  }

  // 올린 뒤 그 건의 상태만 바꾼다 — 목록 전체를 다시 받으면 편집 중인 캡션이 날아간다
  function patchItem(key: string, state: PostState) {
    setData((prev) =>
      prev ? { ...prev, items: prev.items.map((i) => (i.key === key ? { ...i, ...state } : i)) } : prev,
    );
    // 서버도 똑같이 한다 — 올라간 채널은 올릴 목록에서 빠지고, 남은 채널이 없으면 목록에서 사라진다
    setQueue((prev) =>
      prev
        ? {
            ...prev,
            items: prev.items.flatMap((i) => {
              if (i.key !== key || !i.queued) return [i];
              const left = i.queued.channels.filter((c) => !state.posted[c]);
              return left.length ? [{ ...i, ...state, queued: { ...i.queued, channels: left } }] : [];
            }),
          }
        : prev,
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
        description="그날 시행된 법령, 발의된 법안, 본회의에서 표결한 법안을 보고 채널별로 골라 올립니다. SNS 버튼은 토큰이 연결된 채널만 보여요"
      />
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex overflow-hidden rounded-xl border border-border text-[13px] font-semibold">
          {(Object.keys(KIND_LABEL) as Kind[]).map((k) => (
            <button key={k} type="button" onClick={() => switchKind(k)} className={filterBtn(kind === k)}>
              {KIND_LABEL[k]}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          {kind === "vote" && <DayStep to={data?.prev_day} onGo={setDay} label="이전 표결일" icon={ChevronLeft} />}
          <input
            type="date"
            value={day ?? data?.day ?? ""}
            onChange={(e) => e.target.value && setDay(e.target.value)}
            className="h-10 rounded-xl border border-border bg-bg px-3 text-[14px] tnum"
            aria-label={DAY_LABEL[kind]}
          />
          {kind === "vote" && <DayStep to={data?.next_day} onGo={setDay} label="다음 표결일" icon={ChevronRight} />}
        </div>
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
          <PostCard
            key={item.key}
            item={item}
            queued={queue?.items.find((i) => i.key === item.key)?.queued ?? null}
            ready={queue !== null}
            queue={queueOps}
            channels={data?.channels ?? []}
            onChange={(state) => patchItem(item.key, state)}
          />
        ))}
      </ul>

      {queue && <QueuePanel data={queue} queue={queueOps} reload={loadQueue} onChange={patchItem} />}
    </div>
  );
}

/** 본회의가 열린 날로만 건너뛴다. */
function DayStep({
  to,
  onGo,
  label,
  icon: Icon,
}: {
  to: string | null | undefined;
  onGo: (day: string) => void;
  label: string;
  icon: typeof ChevronLeft;
}) {
  return (
    <button
      type="button"
      disabled={!to}
      onClick={() => to && onGo(to)}
      title={to ? `${label} · ${formatMonthDay(to)}` : `${label} 없음`}
      aria-label={label}
      className="flex h-10 w-10 items-center justify-center rounded-xl border border-border hover:bg-sunken disabled:opacity-30"
    >
      <Icon className="h-4 w-4" />
    </button>
  );
}

const NONE_TEXT: Record<Kind, string> = {
  law: "이날 시행되는 법령이 없어요.",
  bill: "이날 발의된 법안이 없어요.",
  vote: "이날 본회의에서 표결한 법안이 없어요. 화살표로 표결이 있던 날을 볼 수 있어요.",
};

function emptyText(kind: Kind, filter: Filter, total: number): string {
  if (total === 0) return NONE_TEXT[kind];
  if (filter === "life") return "생활·사업자에 영향이 있다고 분류된 요약이 없어요. 영향도는 11월분 이후 요약(v5)에만 붙어요.";
  return "이날 시행되는 법률이 없어요. '전부'에서 시행령·규칙을 볼 수 있어요.";
}

/** 채널별 본문 글자 수 상한 — 텔레그램 사진 캡션 1024 · 스레드 500 · 인스타 2200 */
const LIMITS: Record<string, number> = { telegram: 1024, threads: 500, instagram: 2200 };

/** 창을 닫아도 고친 본문은 남긴다 — 올릴 목록에 담긴 건은 저장된 본문을 따른다. */
function useCaption(item: AdminPostItem, queued: AdminPostItem["queued"]) {
  const [caption, setCaption] = useState(queued?.caption ?? item.caption);
  const saved = queued ? (queued.caption ?? item.caption) : null;
  useEffect(() => {
    if (saved !== null) setCaption(saved);
  }, [saved]);
  return [caption, setCaption] as const;
}

/** 본문이 길어 올릴 수 없는 채널. 스레드는 넘치면 끝을 줄여 올리므로 막지 않는다. */
function tooLong(caption: string, channels: string[]): boolean {
  return channels.some((c) => c !== "threads" && caption.trim().length > (LIMITS[c] ?? Infinity));
}

function PostCard({
  item,
  queued,
  ready,
  queue,
  channels,
  onChange,
}: {
  item: AdminPostItem;
  queued: AdminPostItem["queued"];
  ready: boolean; // 올릴 목록을 받아 왔는지 — 그 전에 담으면 이미 저장한 본문을 덮어쓴다
  queue: Queue;
  channels: AdminPostsOut["channels"];
  onChange: (state: PostState) => void;
}) {
  const [open, setOpen] = useState(false);
  const [caption, setCaption] = useCaption(item, queued);
  const [saving, setSaving] = useState(false);
  const [queueError, setQueueError] = useState<string | null>(null);
  const available = openChannels(item, channels);
  const edited = caption.trim() !== item.caption.trim();

  async function toggleQueue() {
    const names = available.map((c) => c.name);
    // 그대로는 못 올리는 본문이면 창을 열어 고치게 한다
    if (!queued && edited && (!caption.trim() || tooLong(caption, names))) return setOpen(true);
    setSaving(true);
    setQueueError(null);
    try {
      if (queued) await queue.remove(item.key);
      else await queue.save(item, { caption: edited ? caption : null, channels: names, album: true });
    } catch (e) {
      setQueueError(message(e, "저장하지 못했어요. 다시 시도해 주세요."));
    }
    setSaving(false);
  }
  const bill = item.kind !== "law";

  return (
    <li className="flex gap-3 rounded-2xl border border-border p-3">
      {/* 카드 미리보기 — 그대로 올라가는 그림 */}
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="hidden w-[96px] shrink-0 self-start overflow-hidden rounded-lg bg-sunken sm:block"
        title="게시 창 열기"
      >
        <Thumb src={`${item.image_url}&thumb=1`} />
      </button>

      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-muted">
          {bill ? (
            <span className="rounded-md bg-proposed/10 px-1.5 py-0.5 font-semibold text-proposed">{item.vote_result ?? "발의"}</span>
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
        {item.vote_counts && <p className="tnum text-[13px] font-semibold">{item.vote_counts}</p>}
        {item.one_liner && <p className="text-[14px] leading-relaxed">{item.one_liner}</p>}
        {!item.easy_name && bill && (
          <p className="text-[13px] text-muted">
            {item.kind === "vote" && item.effective_date < AI_SINCE.vote
              ? `AI 요약이 없어요. ${formatMonthDay(AI_SINCE.vote)} 이후 표결한 법안부터 요약이 들어가요. 카드에는 정식명칭과 표결만 나와요.`
              : `AI 요약이 아직 없어요. 카드에는 정식명칭${item.kind === "vote" ? "과 표결" : ""}만 들어가요.`}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-1">
          {channels
            .filter((c) => item.posted[c.name])
            .map((c) => (
              <PostedChip key={c.name} label={c.label} at={item.posted[c.name]!} />
            ))}
          {available.length > 0 && (
            <button
              type="button"
              onClick={toggleQueue}
              disabled={saving || !ready}
              aria-pressed={!!queued}
              title={queued ? "누르면 올릴 목록에서 빠져요" : "올릴 목록에 담아 두고 나중에 한 번에 올려요"}
              className={`inline-flex h-9 items-center gap-1.5 rounded-xl border px-3.5 text-[13px] font-semibold disabled:opacity-40 ${
                queued ? "border-point bg-point/10 text-point" : "border-border hover:bg-sunken"
              }`}
            >
              {queued ? <Check className="h-3.5 w-3.5" /> : <ListPlus className="h-3.5 w-3.5" />}
              {queued ? "목록에 담김" : "추가하기"}
            </button>
          )}
          {available.length > 0 ? (
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-text px-3.5 text-[13px] font-semibold text-bg hover:opacity-90"
            >
              <Send className="h-3.5 w-3.5" />
              {queued ? "수정 · 바로 올리기" : "게시하기"}{edited && <span className="font-normal opacity-70"> · 본문 수정됨</span>}
            </button>
          ) : (
            channels.every((c) => item.posted[c.name]) && (
              <span className="text-[12px] text-muted">모든 채널에 올라갔어요</span>
            )
          )}
        </div>
        {queueError && <p className="text-[12px] text-red-600 dark:text-red-400">{queueError}</p>}
        {channels
          .filter((c) => c.name in item.pending)
          .map((c) => (
            <PendingNotice key={c.name} item={item} channel={c} stuck={item.pending[c.name]} onChange={onChange} />
          ))}
      </div>

      <PostComposer
        open={open}
        onOpenChange={setOpen}
        item={item}
        queued={queued}
        ready={ready}
        queue={queue}
        channels={channels}
        caption={caption}
        setCaption={setCaption}
        onChange={onChange}
      />
    </li>
  );
}

// 목록 썸네일은 한 번에 하나만 받는다 — 카드 한 장이 서버 CPU 를 1초 가까이 써서, 몰리면 사이트가 느려진다
const thumbQueue: (() => void)[] = [];
let thumbBusy = false;

function nextThumb() {
  if (thumbBusy) return;
  const start = thumbQueue.shift();
  if (!start) return;
  thumbBusy = true;
  start();
}

function thumbDone() {
  thumbBusy = false;
  nextThumb();
}

/** 화면에 들어온 것만, 차례로. 지나쳐 버리면 줄에서 뺀다. */
function Thumb({ src }: { src: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [load, setLoad] = useState(false);
  const loading = useRef(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || load) return;
    const start = () => {
      loading.current = true;
      setLoad(true);
    };
    const watcher = new IntersectionObserver(([entry]) => {
      const at = thumbQueue.indexOf(start);
      if (entry.isIntersecting && at < 0) {
        thumbQueue.push(start);
        nextThumb();
      } else if (!entry.isIntersecting && at >= 0) {
        thumbQueue.splice(at, 1);
      }
    });
    watcher.observe(el);
    return () => {
      watcher.disconnect();
      const at = thumbQueue.indexOf(start);
      if (at >= 0) thumbQueue.splice(at, 1);
    };
  }, [load]);

  function finish() {
    if (!loading.current) return;
    loading.current = false;
    thumbDone();
  }

  // 받는 중에 목록이 바뀌어 사라지면 다음 차례로 넘긴다
  useEffect(() => finish, []);

  return (
    <span ref={ref} className="block aspect-[4/5] w-full">
      {/* eslint-disable-next-line @next/next/no-img-element -- 동적 PNG */}
      {load && <img src={src} alt="" className="h-full w-full object-cover" onLoad={finish} onError={finish} />}
    </span>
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

/**
 * 결과를 못 적은 채널 — 올리는 중이거나, 도중에 끊겨(탭 닫힘 등) 올라갔는지 모르는 상태.
 * 끊긴 건 사람이 채널에서 직접 보고 정리한다. 자동으로 다시 올리면 두 번 나갈 수 있다.
 */
function PendingNotice({
  item,
  channel,
  stuck,
  onChange,
}: {
  item: AdminPostItem;
  channel: Channel;
  stuck: boolean;
  onChange: (state: PostState) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function resolve(outcome: "posted" | "retry") {
    setBusy(true);
    setError(null);
    try {
      const out = await adminFetch<PostState>(`/api/admin/posts/${encodeURIComponent(item.key)}/resolve`, {
        method: "POST",
        body: JSON.stringify({ channel: channel.name, outcome }),
      });
      onChange({ posted: out.posted, pending: out.pending });
    } catch (e) {
      setError(e instanceof Error ? e.message : "처리하지 못했어요. 잠시 후 다시 시도해 주세요.");
      setBusy(false);
    }
  }

  if (!stuck) {
    return (
      <p className="text-[13px] text-muted">
        <b className="font-semibold">{channel.label}</b> 올리는 중이거나 결과를 기다리고 있어요. 6분쯤 지나 새로고침하면 다시
        확인할 수 있어요.
      </p>
    );
  }
  const button = "h-9 rounded-xl border border-border bg-bg px-3 text-[13px] font-semibold hover:bg-sunken disabled:opacity-40";
  return (
    <div className="flex flex-col gap-2 rounded-xl bg-red-50 p-3 dark:bg-red-500/10">
      <p className="text-[13px]">
        <b className="font-bold text-red-600 dark:text-red-400">{channel.label} 확인 필요</b> · 올리는 도중 끊겼어요.{" "}
        {channel.label}에서 글이 올라갔는지 직접 확인해 주세요.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={busy} onClick={() => resolve("posted")} className={button}>
          올라가 있어요
        </button>
        <button type="button" disabled={busy} onClick={() => resolve("retry")} className={button}>
          안 올라갔어요 · 다시 올리기
        </button>
        {error && <span className="text-[12px] text-red-600 dark:text-red-400">{error}</span>}
      </div>
    </div>
  );
}

/** 게시 창 — 카드 미리보기 · 본문 수정 · 채널 체크 → 채널마다 차례로 올리고 진행 상태를 보여 준다 */
function PostComposer({
  open,
  onOpenChange,
  item,
  queued,
  ready,
  queue,
  channels,
  caption,
  setCaption,
  onChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  item: AdminPostItem;
  queued: AdminPostItem["queued"];
  ready: boolean;
  queue: Queue;
  channels: Channel[];
  caption: string;
  setCaption: (v: string) => void;
  onChange: (state: PostState) => void;
}) {
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [steps, setSteps] = useState<Record<string, Step>>({});
  const [busy, setBusy] = useState(false); // 올리는 중
  const [saving, setSaving] = useState(false); // 올릴 목록에 저장하는 중
  const [error, setError] = useState<string | null>(null);
  const [album, setAlbum] = useState(true); // 둘째 장(정당별 표결)도 묶어 올릴지
  const second = item.extra_image_url;

  // 열 때마다 아직 안 올린 채널(담아 둔 건은 저장한 채널)을 체크한다. 올리는 중에 item 이 바뀌어도 다시 하지 않는다
  useEffect(() => {
    if (!open) return;
    const names = openChannels(item, channels).map((c) => c.name);
    setPicked(new Set(queued ? names.filter((n) => queued.channels.includes(n)) : names));
    setAlbum(queued?.album ?? true);
    setSteps({});
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- 여는 순간의 상태만 본다
  }, [open]);

  useLeaveWarning(busy);

  const edited = caption.trim() !== item.caption.trim();
  const length = caption.trim().length;
  const available = openChannels(item, channels);
  const chosen = available.filter((c) => picked.has(c.name));
  // 텔레그램은 1024자를 넘으면 거부된다 · 스레드는 넘치면 끝을 줄여 올린다
  const over = chosen.filter((c) => edited && length > (LIMITS[c.name] ?? Infinity));
  const blocked = edited && tooLong(caption, chosen.map((c) => c.name));
  const sendable = chosen.length > 0 && !blocked && length > 0;
  const savedNames = available.filter((c) => queued?.channels.includes(c.name)).map((c) => c.name);
  const dirty =
    !!queued &&
    (caption.trim() !== (queued.caption ?? item.caption).trim() ||
      album !== queued.album ||
      chosen.map((c) => c.name).join() !== savedNames.join());
  const running = Object.keys(steps).length > 0;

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
    if (queued && dirty) {
      // 올리다 실패해도 목록에는 고친 글이 남게 먼저 저장한다. 지금 안 올리는 채널은 목록에 그대로 둔다
      const keep = available.filter((c) => picked.has(c.name) || savedNames.includes(c.name)).map((c) => c.name);
      try {
        await queue.save(item, { caption: edited ? caption : null, channels: keep, album });
      } catch (e) {
        setBusy(false);
        return setError(message(e, "저장하지 못했어요. 다시 시도해 주세요."));
      }
    }
    const result = await publishTo(item, chosen, { caption: edited ? caption : null, album }, setSteps, onChange);
    setBusy(false);
    if (result === "done") onOpenChange(false);
    else if (result === "lost") setError("응답을 받지 못했어요. 채널에서 직접 확인하고, 이 화면을 새로고침해 주세요.");
    else setError("올리지 못한 채널이 있어요. 아래 상태를 확인해 주세요.");
  }

  async function saveToQueue() {
    setSaving(true);
    setError(null);
    try {
      await queue.save(item, { caption: edited ? caption : null, channels: chosen.map((c) => c.name), album });
      onOpenChange(false);
    } catch (e) {
      setError(message(e, "저장하지 못했어요. 다시 시도해 주세요."));
    }
    setSaving(false);
  }

  async function takeOut() {
    setSaving(true);
    setError(null);
    try {
      await queue.remove(item.key);
      onOpenChange(false);
    } catch (e) {
      setError(message(e, "목록에서 빼지 못했어요. 다시 시도해 주세요."));
    }
    setSaving(false);
  }

  // 담아 둔 건은 그냥 닫아도 고친 내용을 저장한다 — 안 그러면 한 번에 올릴 때 고치기 전 글이 나간다
  function close() {
    if (busy || saving) return;
    if (!dirty || running) return onOpenChange(false);
    if (sendable) return void saveToQueue();
    setError("이대로는 저장할 수 없어요. 본문 길이와 채널을 확인하거나 목록에서 빼 주세요.");
  }

  return (
    <Dialog.Root open={open} onOpenChange={(v) => (v ? onOpenChange(true) : close())}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-scrim/40 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <Dialog.Content
          className={`fixed inset-x-0 bottom-0 z-50 mx-auto flex max-h-[92dvh] ${second ? "max-w-[820px]" : "max-w-[720px]"} flex-col gap-4 overflow-y-auto rounded-t-[20px] bg-bg p-4 pb-[max(16px,env(safe-area-inset-bottom))] sm:bottom-auto sm:top-1/2 sm:-translate-y-1/2 sm:rounded-[20px] sm:p-5`}
          aria-describedby={undefined}
        >
          <div className="flex items-center justify-between">
            <Dialog.Title className="text-[18px] font-bold">게시하기</Dialog.Title>
            <Dialog.Close className="rounded-full p-1.5 text-muted hover:bg-sunken" aria-label="닫기" disabled={busy}>
              <X className="h-5 w-5" />
            </Dialog.Close>
          </div>

          <div className="flex flex-col gap-4 sm:flex-row">
            <div className={`mx-auto flex shrink-0 items-start gap-2 sm:mx-0 ${second ? "w-full max-w-[340px]" : "w-[180px] sm:w-[220px]"}`}>
              <Shot src={item.image_url} caption={second ? "1장 · 요약" : "카드뉴스 · 함께 올라가요"} />
              {second && (
                <div className="flex min-w-0 flex-1 flex-col">
                  <Shot src={second} caption="2장 · 정당별 표결" off={!album} />
                  <label className="mt-1 flex items-center justify-center gap-1.5 text-[12px] font-semibold">
                    <input type="checkbox" checked={album} disabled={busy} onChange={(e) => setAlbum(e.target.checked)} />
                    2장도 함께 올리기
                  </label>
                </div>
              )}
            </div>

            <div className="flex min-w-0 flex-1 flex-col gap-2">
              <div className="flex items-center justify-between">
                <label htmlFor={`caption-${item.key}`} className="text-[13px] font-bold">
                  본문
                </label>
                {edited && !busy && (
                  <button type="button" onClick={() => setCaption(item.caption)} className="text-[12px] text-muted underline-offset-2 hover:underline">
                    기본 문구로
                  </button>
                )}
              </div>
              <textarea
                id={`caption-${item.key}`}
                value={caption}
                disabled={busy}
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
                const step = steps[c.name];
                if (step) return <StepChip key={c.name} label={c.label} step={step} />;
                const at = item.posted[c.name];
                if (at) return <PostedChip key={c.name} label={c.label} at={at} />;
                if (c.name in item.pending) return <StepChip key={c.name} label={c.label} step="unknown" />;
                const on = picked.has(c.name);
                return (
                  <button
                    key={c.name}
                    type="button"
                    role="checkbox"
                    aria-checked={on}
                    disabled={busy}
                    onClick={() => toggle(c.name)}
                    className={`inline-flex h-9 items-center gap-1.5 rounded-xl border px-3 text-[13px] font-semibold disabled:opacity-40 ${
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

          {busy && (
            <p role="status" className="rounded-xl bg-point/10 px-3.5 py-3 text-[14px] font-semibold text-point">
              올리는 중이에요. 끝날 때까지 탭을 닫거나 새로고침하지 마세요.
              <span className="block text-[12px] font-normal text-muted">스레드 · 인스타는 1분쯤 걸릴 수 있어요. 다른 탭을 보는 건 괜찮아요.</span>
            </p>
          )}
          {error && <p className="text-[13px] text-red-600 dark:text-red-400">{error}</p>}

          {queued && !busy && <p className="text-[12px] text-muted">올릴 목록에 담긴 글이에요. 창을 닫아도 고친 내용이 저장돼요.</p>}

          <div className="flex flex-wrap justify-end gap-2">
            {queued && (
              <button
                type="button"
                onClick={takeOut}
                disabled={busy || saving}
                className="mr-auto h-10 rounded-xl px-2 text-[14px] text-muted hover:underline disabled:opacity-40"
              >
                목록에서 빼기
              </button>
            )}
            <Dialog.Close className="h-10 rounded-xl border border-border px-4 text-[14px] font-semibold hover:bg-sunken disabled:opacity-40" disabled={busy || saving}>
              {running || queued ? "닫기" : "취소"}
            </Dialog.Close>
            <button
              type="button"
              onClick={saveToQueue}
              disabled={busy || saving || !ready || !sendable || (!!queued && !dirty)}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-point px-4 text-[14px] font-bold text-point disabled:opacity-40"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <ListPlus className="h-4 w-4" />}
              {queued ? "수정 저장" : "목록에 추가"}
            </button>
            <button
              type="button"
              onClick={submit}
              disabled={busy || saving || !sendable}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-point px-4 text-[14px] font-bold text-on-point disabled:opacity-40"
            >
              {busy && <Loader2 className="h-4 w-4 animate-spin" />}
              {busy ? "올리는 중" : chosen.length === 0 ? "채널을 골라 주세요" : `${chosen.map((c) => c.label).join(" · ")}에 올리기`}
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

const QUEUE_GAP = 5000; // 건 사이 간격 — 텔레그램 채널 분당 20건 한도 (배치의 AUTO_POST_INTERVAL 과 같다)

interface Run {
  items: AdminPostItem[]; // 시작할 때의 목록 — 올라간 건이 목록에서 빠져도 결과를 계속 보여 준다
  steps: Record<string, Record<string, Step>>;
  active: boolean;
}

/** 올릴 목록 — 담아 둔 글을 저장된 내용 그대로, 담은 순서로 한 건씩 올린다. */
function QueuePanel({
  data,
  queue,
  reload,
  onChange,
}: {
  data: AdminQueueOut;
  queue: Queue;
  reload: () => Promise<void>;
  onChange: (key: string, state: PostState) => void;
}) {
  const [open, setOpen] = useState(false);
  const [run, setRun] = useState<Run | null>(null);
  const [loading, setLoading] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const stop = useRef(false);
  const busy = run?.active ?? false;
  useLeaveWarning(busy);

  const targetsOf = (item: AdminPostItem) =>
    openChannels(item, data.channels).filter((c) => item.queued?.channels.includes(c.name));
  const ready = data.items.filter((i) => targetsOf(i).length > 0);

  async function refresh() {
    setLoading(true);
    try {
      await reload();
    } catch (e) {
      setError((prev) => prev ?? message(e, "올릴 목록을 불러오지 못했어요."));
    }
    setLoading(false);
  }

  function toggle(next: boolean) {
    if (busy) return;
    setOpen(next);
    setRun(null);
    setError(null);
    if (next) void refresh(); // 다른 기기에서 고친 내용까지 보고 올리게
  }

  async function start() {
    const items = ready;
    stop.current = false;
    setStopping(false);
    setError(null);
    setRun({ items, steps: {}, active: true });
    let failed = 0;
    for (const [n, item] of items.entries()) {
      if (n) await new Promise((done) => setTimeout(done, QUEUE_GAP));
      if (stop.current) break;
      const result = await publishTo(
        item,
        targetsOf(item),
        { caption: item.queued?.caption ?? null, album: item.queued?.album ?? true },
        (steps) => setRun((prev) => prev && { ...prev, steps: { ...prev.steps, [item.key]: steps } }),
        (state) => onChange(item.key, state),
      );
      if (result === "lost") {
        setError("응답을 받지 못해 여기서 멈췄어요. '확인 필요'인 채널에 글이 올라갔는지 직접 확인해 주세요.");
        break;
      }
      if (result === "failed") failed += 1;
    }
    if (failed) setError(`${failed}건은 올리지 못한 채널이 있어요. 목록에 남겨 뒀으니 고쳐서 다시 올릴 수 있어요.`);
    await refresh();
    setRun((prev) => prev && { ...prev, active: false });
  }

  if (data.items.length === 0 && !open) return null;
  const rows = run?.items ?? data.items;
  const finished = run ? run.items.filter((i) => Object.keys(run.steps[i.key] ?? {}).length && Object.values(run.steps[i.key]).every((s) => s === "done")).length : 0;

  return (
    <Dialog.Root open={open} onOpenChange={toggle}>
      <Dialog.Trigger className="sticky bottom-4 z-30 mx-auto inline-flex h-12 items-center gap-2 rounded-full bg-point px-5 text-[14px] font-bold text-on-point shadow-lg">
        <Send className="h-4 w-4" /> 올릴 목록 <span className="tnum">{data.items.length}건</span>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-scrim/40" />
        <Dialog.Content
          className="fixed inset-x-0 bottom-0 z-40 mx-auto flex max-h-[92dvh] max-w-[720px] flex-col gap-4 rounded-t-[20px] bg-bg p-4 pb-[max(16px,env(safe-area-inset-bottom))] sm:bottom-auto sm:top-1/2 sm:-translate-y-1/2 sm:rounded-[20px] sm:p-5"
          aria-describedby={undefined}
        >
          <div className="flex items-center justify-between">
            <Dialog.Title className="text-[18px] font-bold">올릴 목록</Dialog.Title>
            <Dialog.Close className="rounded-full p-1.5 text-muted hover:bg-sunken disabled:opacity-40" aria-label="닫기" disabled={busy}>
              <X className="h-5 w-5" />
            </Dialog.Close>
          </div>

          {rows.length === 0 && <p className="text-[14px] text-muted">담아 둔 글이 없어요.</p>}
          <ul className="flex min-h-0 flex-col divide-y divide-border overflow-y-auto">
            {rows.map((item) => (
              <QueueRow
                key={item.key}
                // 올린 뒤에는 최신 상태(확인 필요 등)를 보여 준다
                item={data.items.find((i) => i.key === item.key) ?? item}
                steps={run?.steps[item.key]}
                locked={run !== null}
                channels={data.channels}
                queue={queue}
                onChange={(state) => onChange(item.key, state)}
              />
            ))}
          </ul>

          {busy && (
            <p role="status" className="rounded-xl bg-point/10 px-3.5 py-3 text-[14px] font-semibold text-point">
              {stopping ? "지금 올리는 글까지만 올리고 멈춰요." : `${rows.length}건 중 ${finished}건 올렸어요. 끝날 때까지 탭을 닫거나 새로고침하지 마세요.`}
            </p>
          )}
          {run && !busy && !error && (
            <p role="status" className="text-[14px] font-semibold">
              {finished === rows.length ? `${finished}건을 모두 올렸어요.` : `${finished}건을 올리고 멈췄어요. 나머지는 목록에 남아 있어요.`}
            </p>
          )}
          {error && <p className="text-[13px] text-red-600 dark:text-red-400">{error}</p>}

          <div className="flex justify-end gap-2">
            {busy ? (
              <button
                type="button"
                disabled={stopping}
                onClick={() => {
                  stop.current = true;
                  setStopping(true);
                }}
                className="h-10 rounded-xl border border-border px-4 text-[14px] font-semibold hover:bg-sunken disabled:opacity-40"
              >
                멈추기
              </button>
            ) : run ? (
              <button
                type="button"
                onClick={() => (data.items.length ? (setRun(null), setError(null)) : toggle(false))}
                className="h-10 rounded-xl border border-border px-4 text-[14px] font-semibold hover:bg-sunken"
              >
                {data.items.length ? `남은 ${data.items.length}건 보기` : "닫기"}
              </button>
            ) : null}
            {(!run || busy) && (
              <button
                type="button"
                onClick={start}
                disabled={busy || loading || ready.length === 0}
                className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-point px-4 text-[14px] font-bold text-on-point disabled:opacity-40"
              >
                {(busy || loading) && <Loader2 className="h-4 w-4 animate-spin" />}
                {busy ? "올리는 중" : `${ready.length}건 한 번에 올리기`}
              </button>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function QueueRow({
  item,
  steps,
  locked,
  channels,
  queue,
  onChange,
}: {
  item: AdminPostItem;
  steps: Record<string, Step> | undefined;
  locked: boolean;
  channels: Channel[];
  queue: Queue;
  onChange: (state: PostState) => void;
}) {
  const [open, setOpen] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [caption, setCaption] = useCaption(item, item.queued);
  const picked = openChannels(item, channels).filter((c) => item.queued?.channels.includes(c.name));
  const button = "h-9 rounded-xl border border-border px-3 text-[13px] font-semibold hover:bg-sunken disabled:opacity-40";

  async function remove() {
    setRemoving(true);
    setError(null);
    try {
      await queue.remove(item.key);
    } catch (e) {
      setError(message(e, "목록에서 빼지 못했어요."));
      setRemoving(false);
    }
  }

  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-[12px] text-muted">
            {KIND_LABEL[item.kind as Kind]} · {formatMonthDay(item.effective_date)}
            {item.queued?.caption && <b className="font-semibold text-point"> · 본문 수정됨</b>}
          </p>
          <p className="text-[15px] font-bold leading-snug">{item.easy_name ?? item.official_name}</p>
          <p className="line-clamp-2 whitespace-pre-line text-[13px] text-muted">{(item.queued?.caption ?? item.caption).replace(/\n+/g, "\n")}</p>
        </div>
        {!locked && (
          <div className="flex shrink-0 gap-1.5">
            {picked.length > 0 && (
              <button type="button" onClick={() => setOpen(true)} className={button}>
                수정
              </button>
            )}
            <button type="button" onClick={remove} disabled={removing} className={button}>
              빼기
            </button>
          </div>
        )}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {steps
          ? channels.filter((c) => steps[c.name]).map((c) => <StepChip key={c.name} label={c.label} step={steps[c.name]} />)
          : picked.map((c) => (
              <span key={c.name} className="rounded-lg bg-sunken px-2 py-1 text-[12px] font-semibold text-muted">
                {c.label}
              </span>
            ))}
      </div>
      {!steps &&
        channels
          .filter((c) => c.name in item.pending)
          .map((c) => <PendingNotice key={c.name} item={item} channel={c} stuck={item.pending[c.name]} onChange={onChange} />)}
      {error && <p className="text-[12px] text-red-600 dark:text-red-400">{error}</p>}
      <PostComposer
        open={open}
        onOpenChange={setOpen}
        item={item}
        queued={item.queued}
        ready
        queue={queue}
        channels={channels}
        caption={caption}
        setCaption={setCaption}
        onChange={onChange}
      />
    </li>
  );
}

/** 올라갈 그림 — 누르면 원본 크기로. */
function Shot({ src, caption, off = false }: { src: string; caption: string; off?: boolean }) {
  return (
    <a href={src} target="_blank" rel="noreferrer" title="카드 이미지 크게 보기" className={`block min-w-0 flex-1 ${off ? "opacity-30" : ""}`}>
      {/* eslint-disable-next-line @next/next/no-img-element -- 동적 PNG */}
      <img src={src} alt={`올라갈 카드 이미지 (${caption})`} className="aspect-[4/5] w-full rounded-xl border border-border bg-sunken object-cover" />
      <span className="mt-1 block text-center text-[12px] text-muted">{caption}</span>
    </a>
  );
}

function StepChip({ label, step }: { label: string; step: Step }) {
  const tone = {
    wait: "bg-sunken text-muted",
    busy: "bg-point/10 text-point",
    done: "bg-sunken text-muted",
    fail: "bg-red-50 text-red-600 dark:bg-red-500/10 dark:text-red-400",
    skip: "bg-sunken text-muted",
    unknown: "bg-red-50 text-red-600 dark:bg-red-500/10 dark:text-red-400",
  }[step];
  return (
    <span className={`inline-flex h-9 items-center gap-1.5 rounded-xl px-3 text-[13px] font-semibold ${tone}`}>
      {step === "busy" && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      {step === "done" && <Check className="h-3.5 w-3.5 text-point" />}
      {label} <span className="font-normal">{STEP_TEXT[step]}</span>
    </span>
  );
}
