/**
 * "살펴볼 점" 한 줄 — AI 요약(v6~)이 뽑은, 시행되면 문제가 되거나 우려될 수 있는 점 1~2문장(110자 이내).
 * 한 줄 정리 바로 아래에 붙는다: 피드 카드·리스트·상세 상단 공용. 짧아서 줄 제한을 두지 않는다.
 * 찬반이 아니라 "걸릴 수 있는 부분"이라 경고색 대신 포인트색 꼬리표만 단다.
 */
export function ConcernsLine({ text }: { text: string }) {
  return (
    <p className="text-[14px] leading-[1.55]">
      <span className="mr-1.5 inline-block rounded-md bg-point/10 px-1.5 py-0.5 align-[1px] text-[11px] font-bold leading-none text-point">
        살펴볼 점
      </span>
      {text}
    </p>
  );
}
