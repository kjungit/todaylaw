"use client";

import { useEffect, useState } from "react";

/**
 * 공유하기.
 *
 * · 카카오: OG 태그만 있으면 **스크랩 방식**으로 카드가 자동 구성된다 → 커스텀 템플릿 불필요.
 *   단 JS SDK 앱키가 필요해서, 키가 없으면 버튼을 숨긴다.
 * · X / 페이스북: **키 없이** Intent / Sharer URL 만으로 동작한다.
 * · Web Share API: 모바일에서만. 인스타·틱톡·라인 등을 한 번에 커버한다.
 *   데스크톱에서는 버튼을 숨기고 링크 복사로 대체한다.
 *
 * · 이미지로 저장: 1080×1350 캡처 이미지(/api/capture). 링크 없이 돌아다녀도 "이게 바뀐다"가
 *   전달되도록 비교표까지 담는다. 모바일은 길게 눌러 저장 + 다운로드 버튼 둘 다 제공.
 *
 * 해시태그와 "지금 확인하세요" 류 CTA 는 넣지 않는다 — 정보 서비스지 홍보물이 아니다.
 */
export function ShareSheet({
  title,
  oneLiner,
  imagePath,
  imageFileName,
}: {
  title: string;
  oneLiner?: string | null;
  imagePath?: string;
  imageFileName?: string;
}) {
  const [url, setUrl] = useState("");
  const [canNativeShare, setCanNativeShare] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setUrl(window.location.href);
    setCanNativeShare(typeof navigator !== "undefined" && !!navigator.share);
  }, []);

  const shareText = oneLiner ? `${title}\n${oneLiner}` : title;

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* 권한 거부 시 무시 */
    }
  }

  async function nativeShare() {
    try {
      await navigator.share({ title, text: oneLiner ?? undefined, url });
    } catch {
      /* 사용자가 취소한 경우 */
    }
  }

  if (!url) return null;

  return (
    <div className="mt-8 border-t border-border pt-5">
      <h2 className="text-caption text-muted">공유하기</h2>
      {imagePath && (
        // eslint-disable-next-line @next/next/no-img-element -- 동적 PNG 미리보기라 next/image 최적화가 필요 없다
        <img
          src={imagePath}
          alt={`${title} 공유 이미지 미리보기`}
          width={1080}
          height={1350}
          loading="lazy"
          className="mt-3 h-auto w-40 rounded-lg border border-border"
        />
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <a
          className={LINK_CLASS}
          href={`https://x.com/intent/tweet?text=${encodeURIComponent(shareText)}&url=${encodeURIComponent(url)}`}
          target="_blank"
          rel="noreferrer"
        >
          X
        </a>
        <a
          className={LINK_CLASS}
          href={`https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}`}
          target="_blank"
          rel="noreferrer"
        >
          페이스북
        </a>
        <button type="button" className={LINK_CLASS} onClick={copyLink}>
          {copied ? "복사됨" : "링크 복사"}
        </button>
        {imagePath && (
          <a className={LINK_CLASS} href={imagePath} download={imageFileName}>
            이미지로 저장
          </a>
        )}
        {canNativeShare && (
          <button type="button" className={LINK_CLASS} onClick={nativeShare}>
            더보기
          </button>
        )}
      </div>
      {/* 카카오는 JavaScript 앱키 + 도메인 등록이 필요하다. 키 발급 후 여기에 버튼을 추가한다. */}
      <p className="mt-2 text-micro text-muted">
        카카오톡 공유는 앱키 발급 후 추가됩니다.
      </p>
    </div>
  );
}

const LINK_CLASS =
  "inline-flex min-h-[44px] items-center rounded-lg border border-border px-4 text-caption text-text hover:border-brand hover:text-brand";
