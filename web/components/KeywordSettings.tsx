"use client";

import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";

import { cn } from "@/lib/utils";

const MAX = 10;
const POPULAR = ["육아휴직", "최저임금", "자동차", "연금", "반려동물", "청년", "전기차", "세금", "전세", "근로"];
const STORAGE = "keyword-alerts";

type Settings = { keywords: string[]; today: boolean; week: boolean; bills: boolean };
const DEFAULTS: Settings = { keywords: [], today: true, week: false, bills: false };

/** 오늘 시행 목록 한 줄 — 미리보기 검색용 */
export type Searchable = { title: string; text: string };

/**
 * 관심 키워드 알림 (Keywords / DeskKeywords).
 * 알림 발송 서버가 아직 없어 설정은 이 브라우저에만 저장한다. 로그인이 붙으면 서버로 옮긴다.
 */
export function KeywordSettings({ todayItems }: { todayItems: Searchable[] }) {
  const [s, setS] = useState<Settings>(DEFAULTS);
  const [input, setInput] = useState("");
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE);
      if (raw) setS({ ...DEFAULTS, ...JSON.parse(raw) });
    } catch {
      /* 저장소를 못 쓰면 기본값으로 */
    }
    setLoaded(true);
  }, []);

  function save(next: Settings) {
    setS(next);
    try {
      localStorage.setItem(STORAGE, JSON.stringify(next));
    } catch {
      /* 사생활 보호 모드 */
    }
  }

  function add(raw: string) {
    const kw = raw.trim().slice(0, 20);
    if (!kw || s.keywords.includes(kw) || s.keywords.length >= MAX) return;
    save({ ...s, keywords: [...s.keywords, kw] });
    setInput("");
  }

  const first = s.keywords[0];
  const hits = first ? todayItems.filter((i) => i.text.includes(first)) : [];

  return (
    <>
      <section className="flex flex-col gap-2.5 p-4">
        <span className="text-[12px] font-semibold text-muted">알림 미리보기</span>
        <div className="flex gap-3 rounded-[18px] border border-border bg-sunken px-3.5 py-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[9px] bg-point">
            <span className="h-2.5 w-2.5 rounded-full bg-white" />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="text-[12px]">
              <b className="font-bold">오늘의 법</b> <span className="text-muted">오전 8:00</span>
            </span>
            <span className="text-[14px] font-bold">
              {first ? `'${first}' 관련 법이 오늘부터 시행돼요` : "키워드를 등록하면 이렇게 알려드려요"}
            </span>
            <span className="truncate text-[13px] text-muted">
              {hits.length > 0
                ? `${hits[0].title}${hits.length > 1 ? ` 외 ${hits.length - 1}건` : ""}`
                : first
                  ? "오늘은 관련 법이 없어요 — 있는 날에만 알려드려요"
                  : "예: '전세' 관련 법이 오늘부터 시행돼요"}
            </span>
          </div>
        </div>
      </section>

      <section className="flex flex-col gap-3 border-b-8 border-sunken px-4 pb-[18px] pt-2">
        <div className="flex items-baseline justify-between">
          <h2 className="text-[16px] font-bold">내 키워드</h2>
          <span className="tnum text-[12px] text-muted">
            {s.keywords.length} / {MAX}
          </span>
        </div>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            add(input);
          }}
        >
          <label className="flex h-11 min-w-0 flex-1 items-center gap-2 rounded-full border border-border px-4">
            <Search className="h-4 w-4 shrink-0 text-muted" strokeWidth={1.8} />
            <span className="sr-only">키워드 입력</span>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="예: 육아휴직, 전기차"
              maxLength={20}
              className="min-w-0 flex-1 bg-transparent text-[15px] outline-none placeholder:text-muted"
            />
          </label>
          <button
            type="submit"
            disabled={!input.trim() || s.keywords.length >= MAX}
            className="h-11 shrink-0 rounded-full bg-text px-[18px] text-[15px] font-bold text-bg disabled:opacity-40"
          >
            추가
          </button>
        </form>
        {loaded && s.keywords.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {s.keywords.map((k) => (
              <button
                key={k}
                type="button"
                aria-label={`${k} 삭제`}
                onClick={() => save({ ...s, keywords: s.keywords.filter((x) => x !== k) })}
                className="flex h-9 items-center gap-1 rounded-full border border-point bg-point/[.08] pl-3.5 pr-2 text-[14px] font-semibold"
              >
                {k}
                <X className="h-4 w-4" strokeWidth={2} />
              </button>
            ))}
          </div>
        )}
        <span className="text-[13px] font-semibold text-muted">많이 등록하는 키워드</span>
        <div className="flex flex-wrap gap-2">
          {POPULAR.filter((k) => !s.keywords.includes(k)).map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => add(k)}
              disabled={s.keywords.length >= MAX}
              className="h-9 rounded-full border border-border px-3.5 text-[14px] hover:bg-sunken disabled:opacity-40"
            >
              + {k}
            </button>
          ))}
        </div>
      </section>

      <section className="px-4 pt-[18px]">
        <h2 className="text-[16px] font-bold">알림 설정</h2>
        <Switch
          label="오늘 시행 알림"
          sub="매일 오전 8시, 키워드 관련 법이 있을 때만"
          on={s.today}
          onChange={(v) => save({ ...s, today: v })}
        />
        <Switch
          label="시행 7일 전 미리 알림"
          sub="곧 바뀌는 법을 미리 알려드려요"
          on={s.week}
          onChange={(v) => save({ ...s, week: v })}
        />
        <Switch
          label="관련 법안 발의 알림"
          sub="키워드 관련 법안이 새로 발의되면"
          on={s.bills}
          onChange={(v) => save({ ...s, bills: v })}
        />
      </section>

      <p className="px-4 pt-3 text-[12px] text-muted">
        지금은 설정이 이 브라우저에만 저장돼요. 알림 발송은 로그인 기능과 함께 열려요.
      </p>

      <section className="mx-4 my-5 flex flex-col gap-2 rounded-[14px] border border-border px-4 py-3.5">
        <h3 className="text-[14px] font-bold md:hidden">아이폰은 홈 화면에 추가해야 알림을 받을 수 있어요</h3>
        <p className="text-[13px] text-muted md:hidden">
          Safari 아래쪽 공유 버튼 → &apos;홈 화면에 추가&apos; → 추가한 앱에서 알림 허용
        </p>
        <h3 className="hidden text-[14px] font-bold md:block">PC에서는 브라우저 알림만 허용하면 돼요</h3>
        <p className="hidden text-[13px] text-muted md:block">
          주소창 왼쪽 사이트 정보 아이콘 → 알림 → 허용. 휴대폰에서도 받으려면 모바일에서 한 번 더 설정해 주세요.
        </p>
      </section>
    </>
  );
}

function Switch({ label, sub, on, onChange }: { label: string; sub: string; on: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      onClick={() => onChange(!on)}
      className="flex min-h-[60px] w-full items-center justify-between gap-3 border-b border-border text-left"
    >
      <span className="flex flex-col">
        <span className="text-[15px] font-semibold">{label}</span>
        <span className="text-[12px] text-muted">{sub}</span>
      </span>
      <span className={cn("flex h-7 w-12 shrink-0 rounded-full p-[3px] transition-colors", on ? "bg-point" : "bg-switch-off")}>
        <span className={cn("h-[22px] w-[22px] rounded-full bg-white shadow transition-transform", on && "translate-x-5")} />
      </span>
    </button>
  );
}
