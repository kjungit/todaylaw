/**
 * 공유 채널 — 키 없이 URL 만으로 되는 것들 (.docs/07 1절).
 * 카카오톡은 JS SDK 앱키가 필요해서, 키가 나오기 전까지는 기기 공유 시트(없으면 링크 복사)로 대신한다.
 */
export type ShareTarget = {
  url: string;
  title: string;
  text?: string | null;
  /** 카카오 SDK 공유 카드용 이미지(절대 URL) — 있으면 피드 템플릿, 없으면 스크랩 */
  imageUrl?: string;
};

export type Channel = {
  key: string;
  label: string;
  short: string; // 원형 버튼 안 글자
  href?: (t: ShareTarget) => string;
};

const e = encodeURIComponent;

export const CHANNELS: Channel[] = [
  { key: "kakao", label: "카카오톡", short: "카" },
  { key: "x", label: "X", short: "X", href: (t) => `https://x.com/intent/tweet?text=${e(t.title)}&url=${e(t.url)}` },
  {
    key: "threads",
    label: "쓰레드",
    short: "쓰",
    href: (t) => `https://www.threads.net/intent/post?text=${e(`${t.title} ${t.url}`)}`,
  },
  { key: "facebook", label: "페이스북", short: "페", href: (t) => `https://www.facebook.com/sharer/sharer.php?u=${e(t.url)}` },
  { key: "band", label: "밴드", short: "밴", href: (t) => `https://band.us/plugin/share?body=${e(`${t.title}\n${t.url}`)}&route=${e(t.url)}` },
  { key: "blog", label: "블로그", short: "블", href: (t) => `https://blog.naver.com/openapi/share?url=${e(t.url)}&title=${e(t.title)}` },
  { key: "telegram", label: "텔레그램", short: "텔", href: (t) => `https://t.me/share/url?url=${e(t.url)}&text=${e(t.title)}` },
];

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** 기기 공유 시트. 없거나 취소하면 false. */
export async function nativeShare(t: ShareTarget): Promise<boolean> {
  if (typeof navigator === "undefined" || !navigator.share) return false;
  try {
    await navigator.share({ title: t.title, text: t.text ?? undefined, url: t.url });
    return true;
  } catch {
    return false;
  }
}

/** 이미지 공유: 파일 공유가 되는 기기(모바일)는 공유 시트, 아니면 다운로드. */
export async function shareImages(paths: string[], fileName: (i: number) => string, title: string) {
  const files = await Promise.all(
    paths.map(async (p, i) => {
      const blob = await (await fetch(p)).blob();
      return new File([blob], fileName(i), { type: "image/png" });
    }),
  );
  if (navigator.canShare?.({ files })) {
    try {
      await navigator.share({ files, title });
      return;
    } catch {
      /* 취소 */
      return;
    }
  }
  files.forEach(download);
}

export async function downloadImages(paths: string[], fileName: (i: number) => string) {
  for (const [i, p] of paths.entries()) {
    const blob = await (await fetch(p)).blob();
    download(new File([blob], fileName(i), { type: "image/png" }));
  }
}

function download(file: File) {
  const url = URL.createObjectURL(file);
  const a = document.createElement("a");
  a.href = url;
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
