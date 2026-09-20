import type { DiffRow } from "@/lib/types";

/**
 * 개정 전/후 비교표 — 이 서비스의 시그니처.
 *
 * 국가법령정보센터에서는 사용자가 두 버전을 직접 열어 비교해야 한다.
 * 우리는 이력 테이블이 있어 자동으로 만든다.
 *
 * 중요: **없을 때의 레이아웃이 자연스러워야 한다.** 개정문 파싱은 100% 자동화가
 * 불가능해서 비교표가 비는 경우가 정상적으로 발생한다(폴백은 예외가 아니다).
 */
export function DiffTable({ rows }: { rows: DiffRow[] }) {
  if (rows.length === 0) return null;

  return (
    <section className="mt-8">
      <h2 className="text-title">무엇이 바뀌나요?</h2>
      <p className="mt-1 text-micro text-muted">법령 원문에서 발췌한 것으로, AI가 작성한 내용이 아닙니다.</p>

      <div className="mt-3 space-y-3">
        {rows.map((row, i) => (
          <div key={`${row.article_label}-${i}`} className="card overflow-hidden">
            <p className="border-b border-border bg-sunken px-4 py-2 text-caption text-muted">
              {row.article_label}
              {row.parse_status === "partial" && (
                <span className="ml-2 text-micro">· 개정 전 조문이 아직 수집되지 않았습니다</span>
              )}
            </p>

            {/* 모바일은 상하 배치, 데스크톱은 좌우 2컬럼.
                한글에서 좁은 2컬럼은 읽기 어렵다. */}
            <div className="grid gap-px bg-border sm:grid-cols-2">
              <Cell label="개정 전" text={row.before} emptyLabel="신설 — 기존 조문 없음" />
              <Cell label="개정 후" text={row.after} emptyLabel="삭제됨" highlight />
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function Cell({
  label,
  text,
  emptyLabel,
  highlight = false,
}: {
  label: string;
  text: string | null;
  emptyLabel: string;
  highlight?: boolean;
}) {
  return (
    <div className="bg-sunken p-4">
      <p className="text-micro text-muted">{label}</p>
      <p className={`mt-1.5 text-body ${text ? (highlight ? "text-text" : "text-muted") : "text-muted italic"}`}>
        {text ?? emptyLabel}
      </p>
    </div>
  );
}

/** 비교표를 만들지 못했을 때 자리를 자연스럽게 채운다. */
export function DiffUnavailable() {
  return (
    <section className="mt-8">
      <h2 className="text-title">무엇이 바뀌나요?</h2>
      <p className="mt-2 text-body text-muted">
        이 법령은 개정 내용을 자동으로 대비하지 못했습니다. 아래 원문에서 직접 확인해 주세요.
      </p>
    </section>
  );
}
