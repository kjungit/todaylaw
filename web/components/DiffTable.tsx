import type { DiffRow } from "@/lib/types";

/**
 * 개정 전/후 비교표 — 이 서비스의 시그니처.
 *
 * 출처는 법제처 신구법 비교 API 다. 법제처 스스로 "시스템 자동 생성, 참고용"이라고
 * 명시하므로 같은 취지의 고지를 표 아래에 붙인다(docs/03 2-5절).
 *
 * 중요: **없을 때의 레이아웃이 자연스러워야 한다.** 개정문 파싱은 100% 자동화가
 * 불가능해서 비교표가 비는 경우가 정상적으로 발생한다(폴백은 예외가 아니다).
 */
export function DiffTable({ rows }: { rows: DiffRow[] }) {
  if (rows.length === 0) return null;

  return (
    <section className="mt-8">
      <h2 className="text-title">무엇이 바뀌나요?</h2>
      <p className="mt-1 text-micro text-muted">
        법제처 신구법 비교에서 가져온 것으로, AI가 작성한 내용이 아닙니다. 법제처가 시스템으로 자동
        생성한 참고용 자료이므로 정확한 개정 내용은 법령 원문을 확인해 주세요.
      </p>

      <div className="mt-3 space-y-3">
        {rows.map((row, i) => (
          <div key={`${row.article_label}-${i}`} className="card overflow-hidden">
            <p className="border-b border-border bg-sunken px-4 py-2 text-caption text-muted">
              {row.article_label}
              {row.article_title && ` (${row.article_title})`}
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

/**
 * 신구법 데이터가 없을 때 자리를 자연스럽게 채운다.
 * 개정문 원문이 있으면 그대로 보여준다 — 해석 없이 원문 발췌만.
 */
export function DiffUnavailable({ rawClauses = [] }: { rawClauses?: string[] }) {
  return (
    <section className="mt-8">
      <h2 className="text-title">무엇이 바뀌나요?</h2>
      {rawClauses.length > 0 ? (
        <>
          <p className="mt-1 text-micro text-muted">
            개정 전/후를 자동으로 대비하지 못해 개정문 원문을 그대로 보여드립니다.
          </p>
          <ul className="mt-3 space-y-2 rounded-lg bg-sunken p-4 text-body">
            {rawClauses.map((clause, i) => (
              <li key={i}>{clause}</li>
            ))}
          </ul>
        </>
      ) : (
        <p className="mt-2 text-body text-muted">
          이 법령은 개정 내용을 자동으로 대비하지 못했습니다. 아래 원문에서 직접 확인해 주세요.
        </p>
      )}
    </section>
  );
}
