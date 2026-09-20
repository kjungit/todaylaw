/**
 * AI 생성물 영역.
 *
 * 영역 구분(함몰 배경 + 좌측 보더)만으로 충분하다. 카드마다 "AI" 뱃지를 반복 노출하면
 * 시각적 소음이 된다. 캡션은 작게 한 줄.
 */
export function AIBlock({ children }: { children: React.ReactNode }) {
  return (
    <div className="ai-block">
      <div className="text-body text-text">{children}</div>
      <p className="mt-2 text-micro text-muted">AI가 작성한 참고용 설명입니다.</p>
    </div>
  );
}

/** 카드 안의 짧은 AI 문장에 붙이는 한 줄 캡션. */
export function AICaption() {
  return <p className="text-micro text-muted">AI가 작성한 설명입니다.</p>;
}
