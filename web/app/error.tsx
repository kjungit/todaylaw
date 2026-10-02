"use client";

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="mx-auto max-w-prose px-4 py-20 text-center">
      <h1 className="text-display">불러오지 못했습니다</h1>
      <p className="mt-3 text-body text-muted">
        법령 정보를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.
      </p>
      <button
        type="button"
        onClick={reset}
        className="mt-6 inline-flex min-h-[44px] items-center rounded-lg border border-border px-4 text-body text-brand hover:border-brand"
      >
        다시 시도
      </button>
    </div>
  );
}
