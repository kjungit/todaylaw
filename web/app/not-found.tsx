import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-prose px-4 py-20 text-center">
      <h1 className="text-display">찾을 수 없습니다</h1>
      <p className="mt-3 text-body text-muted">
        요청하신 법령이나 법안이 없습니다. 아직 수집되지 않았을 수 있습니다.
      </p>
      <Link href="/" className="mt-6 inline-block text-body text-brand hover:underline">
        홈으로 돌아가기
      </Link>
    </div>
  );
}
