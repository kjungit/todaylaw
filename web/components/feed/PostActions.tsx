"use client";

import { ExternalLink, FileText, Image as ImageIcon, Share, ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { ShareSheet, type ShareInfo } from "@/components/ShareSheet";
import { API_BASE } from "@/lib/api";
import { getToken, logout, rememberLoginOrigin } from "@/lib/auth";
import type { ReactionOut } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * 좋아요/싫어요는 로그인 전이라 개발용 스텁 인증이다 — 운영 빌드에서는 기본으로 숨긴다
 * (API 의 REACTIONS_ENABLED 와 짝). 켜려면 NEXT_PUBLIC_REACTIONS_ENABLED=true.
 */
const REACTIONS_ENABLED = process.env.NEXT_PUBLIC_REACTIONS_ENABLED
  ? process.env.NEXT_PUBLIC_REACTIONS_ENABLED === "true"
  : process.env.NODE_ENV !== "production";

/**
 * 로그인 없이 누를 수 있는 개발용 스텁(X-Dev-User) — 켤 때만. 기본은 운영과 같이 로그인 팝업이 뜬다
 * (로컬에서도 로그인 흐름을 그대로 확인할 수 있게). 켜려면 NEXT_PUBLIC_REACTIONS_DEV_STUB=true (API 는 APP_ENV≠prod).
 */
const DEV_STUB = process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_REACTIONS_DEV_STUB === "true";

type Target = { targetType: "law" | "bill"; targetId: string; likes: number; dislikes: number };

/** 좋아요/싫어요 — 1인 1표, 낙관적 업데이트. 로그인(JWT)으로만 — 없으면 로그인 팝업 (개발 스텁을 켠 경우만 예외). */
function useReaction({ targetType, targetId, likes: l0, dislikes: d0 }: Target) {
  const [likes, setLikes] = useState(l0);
  const [dislikes, setDislikes] = useState(d0);
  const [mine, setMine] = useState<1 | -1 | null>(null);
  // 요청이 끝나기 전의 재클릭은 버린다 — 연타하면 낙관적 숫자와 서버 집계가 어긋나고 레이트리밋(분당 60)만 깎인다
  const busy = useRef(false);
  const router = useRouter();

  // 로그인은 보던 화면 위 팝업으로 — 앱 안 이동이어야 /login 가로채기 라우트(@modal)가 모달로 띄운다.
  // location.href 로 가면 전체 로그인 화면으로 넘어가 보던 맥락을 잃는다.
  function askLogin() {
    rememberLoginOrigin();
    router.push("/login", { scroll: false });
  }

  async function react(value: 1 | -1) {
    if (busy.current) return;
    const token = getToken();
    if (!token && !DEV_STUB) {
      // 로그인부터 — 반응은 1인 1표라 익명으로는 받지 않는다
      askLogin();
      return;
    }
    const next = mine === value ? 0 : value;
    const snapshot = { likes, dislikes, mine };
    setMine(next === 0 ? null : (next as 1 | -1));
    setLikes(likes + delta(mine, next, 1));
    setDislikes(dislikes + delta(mine, next, -1));
    busy.current = true;
    try {
      const auth: Record<string, string> = token
        ? { Authorization: `Bearer ${token}` }
        : { "X-Dev-User": devUser() };
      const res = await fetch(`${API_BASE}/api/reactions`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...auth },
        body: JSON.stringify({ target_type: targetType, target_id: targetId, reaction: next }),
      });
      if (res.status === 401 && token) {
        // 토큰 만료(30일) — 조용히 실패하면 "눌러도 안 되는" 버튼이 된다. 지우고 다시 로그인으로.
        logout();
        setLikes(snapshot.likes);
        setDislikes(snapshot.dislikes);
        setMine(snapshot.mine);
        askLogin();
        return;
      }
      if (!res.ok) throw new Error(String(res.status));
      const body: ReactionOut = await res.json();
      setLikes(body.counts.likes);
      setDislikes(body.counts.dislikes);
      setMine((body.my_reaction as 1 | -1 | null) ?? null);
    } catch {
      setLikes(snapshot.likes);
      setDislikes(snapshot.dislikes);
      setMine(snapshot.mine);
    } finally {
      busy.current = false;
    }
  }
  return { likes, dislikes, mine, react };
}

/** 피드 액션 줄 — 좋아요 · 싫어요 · 상세 · 공유 (Post 보드). */
export function PostActions({ share, href, ...target }: Target & { share: ShareInfo; href: string }) {
  const { likes, dislikes, mine, react } = useReaction(target);
  const [open, setOpen] = useState(false);
  const btn = "inline-flex h-10 items-center gap-1.5 px-2.5 text-[13px] text-muted transition-colors";

  return (
    <div className="-mx-2.5 mt-0.5 flex items-center justify-between">
      {REACTIONS_ENABLED && (
        <>
          <button
            type="button"
            onClick={() => react(1)}
            aria-pressed={mine === 1}
            aria-label="좋아요"
            className={cn(btn, "hover:text-point", mine === 1 && "text-point")}
          >
            <ThumbsUp className={cn("h-[18px] w-[18px]", mine === 1 && "fill-current")} strokeWidth={1.8} />
            <span className="tnum">{likes}</span>
          </button>
          <button
            type="button"
            onClick={() => react(-1)}
            aria-pressed={mine === -1}
            aria-label="싫어요"
            className={cn(btn, "hover:text-discarded", mine === -1 && "text-discarded")}
          >
            <ThumbsDown className={cn("h-[18px] w-[18px]", mine === -1 && "fill-current")} strokeWidth={1.8} />
            <span className="tnum">{dislikes}</span>
          </button>
        </>
      )}
      <Link href={href} aria-label="상세 보기" className={cn(btn, "hover:text-text")}>
        <FileText className="h-[18px] w-[18px]" strokeWidth={1.8} />
        상세
      </Link>
      <button type="button" onClick={() => setOpen(true)} aria-label="공유" className={cn(btn, "hover:text-text")}>
        <Share className="h-[18px] w-[18px]" strokeWidth={1.8} />
      </button>
      <ShareSheet info={share} open={open} onOpenChange={setOpen} />
    </div>
  );
}

/**
 * 상세 화면 히어로 아래 — 통계 줄 + 아이콘 액션 바 (LawFeed / BillFeed 보드).
 * 공유: 넓은 화면은 오른쪽 '공유하기' 위젯으로 스크롤, 좁은 화면은 공유 시트.
 */
export function DetailActions({
  share,
  sourceUrl,
  sourceLabel,
  ...target
}: Target & { share: ShareInfo; sourceUrl?: string | null; sourceLabel: string }) {
  const { likes, dislikes, mine, react } = useReaction(target);
  const [open, setOpen] = useState(false);
  const btn = "flex h-11 w-14 items-center justify-center text-muted transition-colors hover:text-text";

  function onShare() {
    const panel = document.getElementById("share");
    if (panel && panel.offsetParent !== null) {
      panel.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    setOpen(true);
  }

  return (
    <>
      {REACTIONS_ENABLED && (
        <div className="flex gap-4 border-t border-border py-3 text-[14px] text-muted">
          <span>
            <b className="tnum font-bold text-text">{likes}</b> 좋아요
          </span>
          <span>
            <b className="tnum font-bold text-text">{dislikes}</b> 싫어요
          </span>
        </div>
      )}
      <div className="flex justify-around border-y border-border">
        {REACTIONS_ENABLED && (
          <>
            <button
              type="button"
              onClick={() => react(1)}
              aria-pressed={mine === 1}
              aria-label="좋아요"
              className={cn(btn, "hover:text-point", mine === 1 && "text-point")}
            >
              <ThumbsUp className={cn("h-5 w-5", mine === 1 && "fill-current")} strokeWidth={1.8} />
            </button>
            <button
              type="button"
              onClick={() => react(-1)}
              aria-pressed={mine === -1}
              aria-label="싫어요"
              className={cn(btn, "hover:text-discarded", mine === -1 && "text-discarded")}
            >
              <ThumbsDown className={cn("h-5 w-5", mine === -1 && "fill-current")} strokeWidth={1.8} />
            </button>
          </>
        )}
        {sourceUrl && (
          <a href={sourceUrl} target="_blank" rel="noreferrer" aria-label={sourceLabel} title={sourceLabel} className={btn}>
            <ExternalLink className="h-5 w-5" strokeWidth={1.8} />
          </a>
        )}
        {share.cardPath && (
          <Link href={share.cardPath} aria-label="카드뉴스 만들기" title="카드뉴스 만들기" className={btn}>
            <ImageIcon className="h-5 w-5" strokeWidth={1.8} />
          </Link>
        )}
        <button type="button" onClick={onShare} aria-label="공유" className={btn}>
          <Share className="h-5 w-5" strokeWidth={1.8} />
        </button>
      </div>
      <ShareSheet info={share} open={open} onOpenChange={setOpen} />
    </>
  );
}

function delta(prev: 1 | -1 | null, next: number, side: 1 | -1): number {
  return (next === side ? 1 : 0) - (prev === side ? 1 : 0);
}

/** 개발용 익명 식별자 (개발 빌드에서 로그인 없이 누를 때만). */
function devUser(): string {
  try {
    let id = localStorage.getItem("dev-user");
    if (!id) {
      id = `dev-${Math.random().toString(36).slice(2, 10)}`;
      localStorage.setItem("dev-user", id);
    }
    return id;
  } catch {
    return "dev-anonymous";
  }
}
