"use client";

import { useState } from "react";

import { API_BASE } from "@/lib/api";
import type { ReactionOut } from "@/lib/types";

/**
 * 좋아요/싫어요. 1인 1표.
 *
 * 낙관적 업데이트로 즉시 반응하고, 실패하면 되돌린다.
 * 인증: 소셜 로그인 앱키가 아직 없어 개발용 `X-Dev-User` 헤더를 쓴다.
 */
export function ReactionButtons({
  targetType,
  targetId,
  initialLikes,
  initialDislikes,
}: {
  targetType: "law" | "bill";
  targetId: string;
  initialLikes: number;
  initialDislikes: number;
}) {
  const [likes, setLikes] = useState(initialLikes);
  const [dislikes, setDislikes] = useState(initialDislikes);
  const [mine, setMine] = useState<1 | -1 | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function react(value: 1 | -1) {
    const next = mine === value ? 0 : value;
    const snapshot = { likes, dislikes, mine };

    // 낙관적 업데이트
    setMine(next === 0 ? null : (next as 1 | -1));
    setLikes(likes + delta(mine, next, 1));
    setDislikes(dislikes + delta(mine, next, -1));
    setError(null);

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
      setError("반응을 저장하지 못했습니다. 잠시 후 다시 시도해 주세요.");
    }
  }

  return (
    <div className="mt-8 border-t border-border pt-5">
      <div className="flex gap-3">
        <Button active={mine === 1} onClick={() => react(1)} label={`👍 ${likes}`} />
        <Button active={mine === -1} onClick={() => react(-1)} label={`👎 ${dislikes}`} />
      </div>
      {error && <p className="mt-2 text-micro text-discarded">{error}</p>}
    </div>
  );
}

function Button({
  active,
  onClick,
  label,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      // 터치 타겟 최소 44×44px
      className={`tnum inline-flex min-h-[44px] min-w-[80px] items-center justify-center rounded-lg border px-4 text-body ${
        active ? "border-brand bg-brand-soft text-text" : "border-border text-muted hover:text-text"
      }`}
    >
      {label}
    </button>
  );
}

function delta(prev: 1 | -1 | null, next: number, side: 1 | -1): number {
  const was = prev === side ? 1 : 0;
  const now = next === side ? 1 : 0;
  return now - was;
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
