"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Download, Image as ImageIcon, Link2, MoreHorizontal, Share } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { loadKakao } from "@/lib/kakao";
import { CHANNELS, copyText, downloadImages, nativeShare, shareImages, type ShareTarget } from "@/lib/share";
import { cn } from "@/lib/utils";

export type ShareInfo = {
  /** 사이트 안 경로 (/law/001766) */
  path: string;
  title: string;
  text?: string | null;
  /** 요약 이미지(1080×1350) 경로 */
  imagePath?: string;
  imageFileName?: string;
  /** 카드뉴스 만들기 경로 — 법령만 */
  cardPath?: string;
  /** 카카오 공유 카드 이미지(800×400) 경로 — 법령·의안만 */
  ogPath?: string;
};

function useTarget(info: ShareInfo): ShareTarget {
  const [origin, setOrigin] = useState("");
  useEffect(() => setOrigin(window.location.origin), []);
  return {
    url: `${origin}${info.path}`,
    title: info.title,
    text: info.text,
    imageUrl: info.ogPath && origin ? `${origin}${info.ogPath}` : undefined,
  };
}

function useFlash(): [string | null, (msg: string) => void] {
  const [msg, setMsg] = useState<string | null>(null);
  return [
    msg,
    (m: string) => {
      setMsg(m);
      setTimeout(() => setMsg(null), 1800);
    },
  ];
}

/**
 * 카카오톡: JS SDK 로 공유 창을 띄운다. 키가 없거나 SDK 가 실패하면
 * 기기 공유 시트 → 링크 복사 순으로 폴백.
 */
async function shareKakao(target: ShareTarget, flash: (m: string) => void) {
  const kakao = await loadKakao();
  if (kakao) {
    try {
      const link = { mobileWebUrl: target.url, webUrl: target.url };
      if (target.imageUrl) {
        kakao.Share.sendDefault({
          objectType: "feed",
          content: {
            title: target.title,
            description: target.text ?? undefined,
            imageUrl: target.imageUrl,
            link,
          },
          buttons: [{ title: "자세히 보기", link }],
        });
      } else {
        // 이미지가 없는 화면은 카카오가 OG 태그를 긁어 카드를 만든다
        kakao.Share.sendScrap({ requestUrl: target.url });
      }
      return;
    } catch {
      /* SDK 실패 — 아래 폴백으로 */
    }
  }
  if (await nativeShare(target)) return;
  if (await copyText(target.url)) flash("링크를 복사했어요. 카카오톡에 붙여 넣어 주세요");
}

function ChannelButton({
  label,
  short,
  onClick,
  href,
  size = 52,
  showLabel = true,
}: {
  label: string;
  short: React.ReactNode;
  onClick?: () => void;
  href?: string;
  size?: 44 | 52;
  showLabel?: boolean;
}) {
  const circle = cn(
    "flex items-center justify-center rounded-full border border-border bg-sunken font-bold",
    size === 52 ? "h-[52px] w-[52px] text-[15px]" : "h-11 w-11 text-[13px]",
  );
  const inner = (
    <>
      <span className={circle}>{short}</span>
      {showLabel && <span className="text-[12px] text-muted">{label}</span>}
    </>
  );
  const cls = "flex min-h-[76px] flex-col items-center gap-1.5";
  return href ? (
    <a href={href} target="_blank" rel="noreferrer" aria-label={`${label}로 공유`} className={showLabel ? cls : undefined}>
      {inner}
    </a>
  ) : (
    <button type="button" onClick={onClick} aria-label={`${label}로 공유`} className={showLabel ? cls : undefined}>
      {inner}
    </button>
  );
}

/** 모바일 공유 시트 (ShareSheet 보드). 데스크톱에서도 같은 시트를 가운데 아래에 띄운다. */
export function ShareSheet({
  info,
  open,
  onOpenChange,
}: {
  info: ShareInfo;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const target = useTarget(info);
  const [flash, setFlash] = useFlash();

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-scrim/40 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <Dialog.Content
          className="fixed inset-x-0 bottom-0 z-50 mx-auto flex max-h-[90dvh] max-w-[480px] flex-col gap-4 overflow-y-auto rounded-t-[20px] bg-bg px-4 pb-[max(24px,env(safe-area-inset-bottom))] pt-2.5 data-[state=open]:animate-in data-[state=open]:slide-in-from-bottom"
          aria-describedby={undefined}
        >
          <span className="mx-auto h-1 w-9 rounded-full bg-border" aria-hidden />
          <Dialog.Title className="text-[18px] font-bold">공유하기</Dialog.Title>

          {info.imagePath && (
            <div className="flex items-center gap-3.5 rounded-2xl bg-sunken p-3.5">
              {/* eslint-disable-next-line @next/next/no-img-element -- 동적 PNG */}
              <img
                src={info.imagePath}
                alt=""
                width={72}
                height={90}
                className="h-[90px] w-[72px] shrink-0 rounded-lg border border-border bg-bg object-cover"
              />
              <div className="flex min-w-0 flex-1 flex-col gap-2">
                <div>
                  <p className="text-[15px] font-bold">요약 이미지로 공유</p>
                  <p className="text-[12px] text-muted">인스타 스토리 · 메신저 · 사진 저장</p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    shareImages([info.imagePath!], () => info.imageFileName ?? "오늘의법.png", info.title)
                  }
                  className="inline-flex h-10 items-center justify-center gap-1.5 self-start rounded-full bg-point px-4 text-[14px] font-bold text-on-point"
                >
                  <Share className="h-4 w-4" />
                  이미지 공유
                </button>
              </div>
            </div>
          )}

          <p className="text-[13px] font-bold text-muted">링크로 공유 · 미리보기 이미지가 함께 붙어요</p>
          <div className="flex items-center gap-3 rounded-[14px] border border-border p-3">
            <span className="flex h-[34px] w-16 shrink-0 items-end rounded-md bg-point/10 p-1.5" aria-hidden>
              <span className="h-1.5 w-8 rounded-full bg-point" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[14px] font-bold">{info.title}</p>
              <p className="truncate text-[12px] text-muted">{target.url.replace(/^https?:\/\//, "")}</p>
            </div>
            <button
              type="button"
              onClick={async () => (await copyText(target.url)) && setFlash("링크를 복사했어요")}
              className="h-9 shrink-0 rounded-full bg-text px-4 text-[13px] font-bold text-bg"
            >
              복사
            </button>
          </div>

          <div className="grid grid-cols-4 gap-y-3.5">
            {CHANNELS.map((ch) => (
              <ChannelButton
                key={ch.key}
                label={ch.label}
                short={ch.short}
                href={ch.href?.(target)}
                onClick={ch.key === "kakao" ? () => shareKakao(target, setFlash) : undefined}
              />
            ))}
            <ChannelButton
              label="더보기"
              short={<MoreHorizontal className="h-5 w-5" />}
              onClick={async () => {
                if (!(await nativeShare(target)) && (await copyText(target.url))) setFlash("링크를 복사했어요");
              }}
            />
          </div>

          <p role="status" aria-live="polite" className="min-h-[18px] text-center text-[13px] font-semibold text-point">
            {flash}
          </p>

          <Dialog.Close className="h-12 rounded-full border border-border text-[15px] font-bold">취소</Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/** 데스크톱 상세의 오른쪽 '공유하기' 위젯 (DeskLaw W5). */
export function SharePanel({ info }: { info: ShareInfo }) {
  const target = useTarget(info);
  const [flash, setFlash] = useFlash();

  return (
    <section id="share" className="flex scroll-mt-4 flex-col gap-3 rounded-2xl border border-border px-4 pb-4 pt-3.5">
      <h2 className="text-[18px] font-bold tracking-[-0.02em]">공유하기</h2>
      <div className="flex items-center gap-2 rounded-full border border-border py-1.5 pl-3 pr-1.5">
        <Link2 className="h-4 w-4 shrink-0 text-muted" aria-hidden />
        <span className="min-w-0 flex-1 truncate text-[13px] text-muted">{target.url.replace(/^https?:\/\//, "")}</span>
        <button
          type="button"
          onClick={async () => (await copyText(target.url)) && setFlash("링크를 복사했어요")}
          className="h-8 shrink-0 rounded-full bg-text px-3 text-[13px] font-bold text-bg"
        >
          링크 복사
        </button>
      </div>
      <div className="grid grid-cols-6 justify-items-center gap-1">
        {CHANNELS.map((ch) => (
          <ChannelButton
            key={ch.key}
            label={ch.label}
            short={ch.short}
            size={44}
            showLabel={false}
            href={ch.href?.(target)}
            onClick={ch.key === "kakao" ? () => shareKakao(target, setFlash) : undefined}
          />
        ))}
      </div>
      {flash && (
        <p role="status" className="text-[13px] font-semibold text-point">
          {flash}
        </p>
      )}
      {info.imagePath && (
        <div className="flex items-center gap-3 border-t border-border pt-3">
          {/* eslint-disable-next-line @next/next/no-img-element -- 동적 PNG */}
          <img
            src={info.imagePath}
            alt=""
            width={72}
            height={90}
            className="h-[90px] w-[72px] shrink-0 rounded-lg border border-border object-cover"
          />
          <div className="flex min-w-0 flex-col items-start gap-2">
            <p className="text-[14px] font-bold">요약 이미지</p>
            <button
              type="button"
              onClick={() => downloadImages([info.imagePath!], () => info.imageFileName ?? "오늘의법.png")}
              className="inline-flex h-9 items-center gap-1.5 rounded-full bg-point px-3.5 text-[13px] font-bold text-on-point"
            >
              <Download className="h-4 w-4" />
              이미지 다운로드
            </button>
            {info.cardPath && (
              <Link href={info.cardPath} className="inline-flex items-center gap-1 text-[13px] font-semibold text-point">
                <ImageIcon className="h-4 w-4" />
                카드뉴스 4장 만들기 →
              </Link>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
