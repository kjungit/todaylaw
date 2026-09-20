import type { SyncHealth } from "@/lib/types";

/**
 * '마지막 동기화 시각'.
 *
 * 수집이 조용히 죽으면 사이트는 멀쩡히 뜨면서 어제 데이터를 계속 보여준다.
 * 이게 최대 운영 리스크라, 상태를 화면 어딘가에 항상 노출한다.
 */
export function SyncFooter({ health }: { health: SyncHealth | null }) {
  if (!health) return null;

  const latest = health.runs
    .map((r) => r.finished_at)
    .filter((v): v is string => !!v)
    .sort()
    .at(-1);

  return (
    <footer className="mt-16 border-t border-border py-6 text-micro text-muted">
      <p>
        출처: 국가법령정보센터(법제처) · 열린국회정보(국회사무처).
        {" "}법적 효력이 있는 내용은 반드시 원문을 확인하세요.
      </p>
      <p className="mt-1.5">
        {latest ? (
          <>
            마지막 동기화 <time dateTime={latest}>{new Date(latest).toLocaleString("ko-KR")}</time>
          </>
        ) : (
          "아직 동기화된 적이 없습니다."
        )}
        {health.stale && <span className="ml-2 text-discarded">· 데이터가 오래되었습니다</span>}
        {health.data_source === "fixture" && (
          <span className="ml-2">· 샘플 데이터 (API 키 미발급)</span>
        )}
      </p>
    </footer>
  );
}
