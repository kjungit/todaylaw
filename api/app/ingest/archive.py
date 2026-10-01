"""법령 본문 원문 아카이브.

전체 조문은 DB에 넣지 않는다(`docs/03_API명세.md` 2절). 본문 응답은 여기에 원문 그대로
보관하고, DB에는 개정된 조문만(`law_article_diffs`) 남긴다. 아카이브가 있으면
비교표를 다시 만들 때 법제처를 재호출하지 않아도 된다.

키는 법령일련번호(MST)다. 같은 MST 의 본문은 불변이므로 덮어써도 내용이 같다.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class RawArchive(Protocol):
    async def put(self, mst: str, payload: dict[str, Any]) -> None: ...

    async def get(self, mst: str) -> dict[str, Any] | None:
        """없으면 None. 호출부가 원본 API 재조회로 폴백한다."""
        ...


class LocalArchive:
    """개발·테스트용. `{base_dir}/law/{MST}.json`."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def _path(self, mst: str) -> Path:
        return self.base_dir / "law" / f"{mst}.json"

    async def put(self, mst: str, payload: dict[str, Any]) -> None:
        path = self._path(mst)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    async def get(self, mst: str) -> dict[str, Any] | None:
        path = self._path(mst)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))


class S3Archive:
    """운영용. `s3://{bucket}/law/{MST}.json`.

    boto3 는 S3 계정을 받은 뒤 의존성에 추가한다. 배치 전용 경로라 동기 호출로 충분하다.
    """

    def __init__(self, bucket: str, region: str) -> None:
        import boto3  # noqa: PLC0415 — S3 를 쓸 때만 필요

        self.bucket = bucket
        self.client = boto3.client("s3", region_name=region)

    @staticmethod
    def _key(mst: str) -> str:
        return f"law/{mst}.json"

    async def put(self, mst: str, payload: dict[str, Any]) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=self._key(mst),
            Body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            ContentType="application/json; charset=utf-8",
        )

    async def get(self, mst: str) -> dict[str, Any] | None:
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=self._key(mst))
        except self.client.exceptions.NoSuchKey:
            return None
        return json.loads(obj["Body"].read())

