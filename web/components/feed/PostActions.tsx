"use client";

import { Check, Share2, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";

import { API_BASE } from "@/lib/api";
import type { ReactionOut } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * 게시물 액션 줄 — 좋아요 / 싫어요 / 공유. 1인 1표, 낙관적 업데이트.
 * 인증: 소셜 로그인 앱키가 아직 없어 개발용 `X-Dev-User` 헤더를 쓴다.
 */
export function PostActions({
  targetType,
  targetId,
  likes: initialLikes,
  dislikes: initialDislikes,
  sharePath,
  shareTitle,
  size = "sm",
}: {
  targetType: "law" | "bill";
  targetId: string;
  likes: number;
  dislikes: number;
  sharePath: string;
  shareTitle: string;
  size?: "sm" | "lg";
}) {
  const [likes, setLikes] = useState(initialLikes);
  const [dislikes, setDislikes] = useState(initialDislikes);
  const [mine, setMine] = useState<1 | -1 | null>(null);
  const [copied, setCopied] = useState(false);

  async function react(value: 1 | -1) {
    const next = mine === value ? 0 : value;
    const snapshot = { likes, dislikes, mine };
    setMine(next === 0 ? null : (next as 1 | -1));
    setLikes(likes + delta(mine, next, 1));
    setDislikes(dislikes + delta(mine, next, -1));
    try {
      const res = await fetch(`${API_BASE}/api/reactions`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Dev-User": devUser() },
        body: JSON.stringify({ target_type: targetType, target_id: targetId, reaction: next }),
      });
      if (!res.ok) throw new Error(String(res.status));
      const body: ReactionOut = await res.json();
      setLikes(body.counts.likes);
      setDislikes(body.counts.dislikes);
      setMine((body.my_reaction as 1 | -1 | null) ?? null);
    } catch {
      setLikes(snapshot.likes);
      setDislikes(snapshot.dislikes);
      setMine(snapshot.mine);
    }
  }

  async function share() {
    const url = `${window.location.origin}${sharePath}`;
    try {
      if (navigator.share) {
        await navigator.share({ title: shareTitle, url });
        return;
      }
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* 사용자가 공유 시트를 닫은 경우 */
    }
  }

  const icon = size === "lg" ? "h-5 w-5" : "h-[18px] w-[18px]";
  const btn =
    "group inline-flex min-h-[40px] items-center gap-1.5 rounded-full px-2 text-caption text-muted transition-colors";

  return (
    <div className="-ml-2 flex items-center gap-4">
      <button
        type="button"
        onClick={() => react(1)}
        aria-pressed={mine === 1}
        aria-label="좋아요"
        className={cn(btn, "hover:text-point", mine === 1 && "text-point")}
      >
        <ThumbsUp className={cn(icon, mine === 1 && "fill-current")} />
        <span className="tnum">{likes || ""}</span>
      </button>
      <button
        type="button"
        onClick={() => react(-1)}
        aria-pressed={mine === -1}
        aria-label="싫어요"
        className={cn(btn, "hover:text-discarded", mine === -1 && "text-discarded")}
      >
        <ThumbsDown className={cn(icon, mine === -1 && "fill-current")} />
        <span className="tnum">{dislikes || ""}</span>
      </button>
      <button type="button" onClick={share} aria-label="공유" className={cn(btn, "hover:text-text")}>
        {copied ? <Check className={icon} /> : <Share2 className={icon} />}
        {copied && <span>링크 복사됨</span>}
      </button>
    </div>
  );
}

function delta(prev: 1 | -1 | null, next: number, side: 1 | -1): number {
  return (next === side ? 1 : 0) - (prev === side ? 1 : 0);
}

/** 개발용 익명 식별자. 실제 로그인이 붙으면 제거한다. */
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
