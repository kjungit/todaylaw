"use client";

import { ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { API_BASE } from "@/lib/api";
import { authHeader, getToken, logout, useAuth } from "@/lib/auth";
import type { MeOut, MyReactionOut } from "@/lib/types";

const PROVIDER_LABEL: Record<string, string> = { kakao: "카카오", google: "구글", dev: "개발용" };

/** 마이페이지 본문 — 프로필 · 내 반응 목록 · 관심 키워드 · 로그아웃 · 탈퇴. */
export function MyPage() {
  const router = useRouter();
  const { nickname } = useAuth();
  const [provider, setProvider] = useState<string | null>(null);
  const [isAdmin, setIsAdmin] = useState(false);
  const [reactions, setReactions] = useState<MyReactionOut[] | null>(null);
  const [failed, setFailed] = useState(false);
  // 전부 나열하면 끝없이 길어진다 — 20개씩 끊어 보여준다 (API 는 최신 200개까지 내려준다)
  const [visible, setVisible] = useState(20);

  useEffect(() => {
    // 서버 스냅샷은 항상 비로그인이라 토큰은 여기서 직접 본다 (hydration 후 1회)
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    (async () => {
      try {
        const [meRes, listRes] = await Promise.all([
          fetch(`${API_BASE}/api/auth/me`, { headers: authHeader() }),
          fetch(`${API_BASE}/api/reactions/me`, { headers: authHeader() }),
        ]);
        if (meRes.status === 401) {
          // 토큰 만료 — 지우고 다시 로그인
          logout();
          router.replace("/login");
          return;
        }
        if (meRes.ok) {
          const me = (await meRes.json()) as MeOut;
          setProvider(me.provider);
          setIsAdmin(me.is_admin ?? false);
        }
        // 반응 API 가 꺼져 있으면(403) 목록만 숨긴다
        setReactions(listRes.ok ? ((await listRes.json()) as MyReactionOut[]) : []);
      } catch {
        setFailed(true);
      }
    })();
  }, [router]);

  function onLogout() {
    logout();
    router.replace("/");
  }

  async function onWithdraw() {
    // 되돌릴 수 없는 동작이라 한 번 더 묻는다
    if (!window.confirm("탈퇴하면 계정과 남긴 반응이 모두 삭제되고 되돌릴 수 없어요. 탈퇴할까요?")) return;
    try {
      const res = await fetch(`${API_BASE}/api/auth/me`, { method: "DELETE", headers: authHeader() });
      if (!res.ok && res.status !== 401) throw new Error(String(res.status));
      logout();
      window.alert("탈퇴가 완료됐어요. 그동안 이용해 주셔서 감사합니다.");
      router.replace("/");
    } catch {
      window.alert("탈퇴 처리에 실패했어요. 잠시 후 다시 시도해 주세요.");
    }
  }

  return (
    <div className="flex flex-col gap-6 px-4 py-6">
      <section className="flex items-center gap-4">
        <span className="flex h-14 w-14 items-center justify-center rounded-full bg-text text-[22px] font-bold text-bg">
          {(nickname ?? "나").slice(0, 1)}
        </span>
        <div className="min-w-0">
          <p className="truncate text-[19px] font-bold">{nickname ?? "로그인된 사용자"}</p>
          {provider && <p className="text-[13px] text-muted">{PROVIDER_LABEL[provider] ?? provider} 로그인</p>}
        </div>
      </section>

      <section>
        <h2 className="mb-2 text-[15px] font-bold">
          내 반응{reactions && reactions.length > 0 && <span className="text-muted"> {reactions.length}</span>}
        </h2>
        {failed && <p className="text-[14px] text-muted">목록을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.</p>}
        {reactions && reactions.length === 0 && (
          <p className="text-[14px] text-muted">아직 남긴 반응이 없어요. 마음에 드는 법령·법안에 반응을 남겨보세요.</p>
        )}
        {reactions && reactions.length > 0 && (
          <ul className="flex flex-col divide-y divide-border">
            {reactions.slice(0, visible).map((r) => (
              <li key={`${r.target_type}-${r.target_id}`}>
                <Link
                  href={`/${r.target_type}/${r.target_id}`}
                  className="flex items-center gap-3 py-3 hover:bg-sunken"
                >
                  {r.my_reaction === 1 ? (
                    <ThumbsUp className="h-[18px] w-[18px] shrink-0 text-point" strokeWidth={1.8} />
                  ) : (
                    <ThumbsDown className="h-[18px] w-[18px] shrink-0 text-discarded" strokeWidth={1.8} />
                  )}
                  <span className="min-w-0 flex-1 truncate text-[15px]">
                    {r.title ?? "(삭제된 항목)"}
                  </span>
                  <span className="tnum shrink-0 text-[12px] text-muted">
                    {new Date(r.reacted_at).toLocaleDateString("ko-KR", { month: "short", day: "numeric" })}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {reactions && reactions.length > visible && (
          <button
            type="button"
            onClick={() => setVisible((v) => v + 20)}
            className="mt-2 flex h-10 w-full items-center justify-center rounded-xl border border-border text-[14px] font-semibold text-muted hover:bg-sunken"
          >
            더보기 ({reactions.length - visible}개 남음)
          </button>
        )}
      </section>

      <section className="flex flex-col gap-2.5">
        {isAdmin && (
          <Link
            href="/admin/posts"
            className="flex h-[48px] items-center justify-center rounded-xl bg-point text-[15px] font-bold text-on-point hover:opacity-90"
          >
            게시 관리 (관리자)
          </Link>
        )}
        <Link
          href="/keywords"
          className="flex h-[48px] items-center justify-center rounded-xl border border-border text-[15px] font-bold hover:bg-sunken"
        >
          관심 키워드 설정
        </Link>
        <button
          type="button"
          onClick={onLogout}
          className="flex h-[48px] items-center justify-center rounded-xl border border-border text-[15px] font-bold text-muted hover:bg-sunken"
        >
          로그아웃
        </button>
        <button
          type="button"
          onClick={onWithdraw}
          className="mt-2 self-center text-[13px] text-muted underline-offset-2 hover:underline"
        >
          회원 탈퇴
        </button>
      </section>
    </div>
  );
}
