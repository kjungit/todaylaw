/**
 * 카카오 JS SDK — 공유 버튼을 처음 누를 때에만 내려받아 초기화한다.
 * JS 키는 공개 전제로 설계된 키라 번들 노출이 무방하고(콘솔의 Web 플랫폼
 * 도메인 등록으로 보호), 키가 없으면 null 을 돌려줘 호출부가 폴백한다.
 */

type KakaoLink = { mobileWebUrl: string; webUrl: string };

export type KakaoSdk = {
  isInitialized(): boolean;
  init(key: string): void;
  Share: {
    sendDefault(opts: {
      objectType: "feed";
      content: { title: string; description?: string; imageUrl: string; link: KakaoLink };
      buttons?: { title: string; link: KakaoLink }[];
    }): void;
    sendScrap(opts: { requestUrl: string }): void;
  };
};

declare global {
  interface Window {
    Kakao?: KakaoSdk;
  }
}

const SDK_URL = "https://t1.kakaocdn.net/kakao_js_sdk/2.7.4/kakao.min.js";

let loading: Promise<KakaoSdk | null> | null = null;

export function loadKakao(): Promise<KakaoSdk | null> {
  const key = process.env.NEXT_PUBLIC_KAKAO_JS_KEY;
  if (!key || typeof window === "undefined") return Promise.resolve(null);
  if (window.Kakao?.isInitialized()) return Promise.resolve(window.Kakao);

  loading ??= new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = SDK_URL;
    script.async = true;
    script.onload = () => {
      try {
        if (!window.Kakao!.isInitialized()) window.Kakao!.init(key);
        resolve(window.Kakao!);
      } catch {
        resolve(null);
      }
    };
    script.onerror = () => {
      loading = null; // 일시적 네트워크 실패면 다음 클릭에서 다시 시도한다
      resolve(null);
    };
    document.head.appendChild(script);
  });
  return loading;
}
