# 운영 배포 · 비밀값

비밀값은 이 저장소와 개인 맥 어디에도 두지 않는다. **Google Secret Manager**(프로젝트 `todaylaw`)에 있고,
Cloud Run(API · 배치 · 웹)이 켜질 때 직접 읽는다. 배포 스크립트도 필요할 때 거기서 꺼내 쓴다.

| 위치 | 내용 |
|---|---|
| `infra/cloudrun/*.env.yaml` | 비밀이 아닌 운영 설정 (사이트 주소 · 모드 등) |
| `infra/cloudrun/*.secrets` | 각 서비스가 읽는 비밀 **이름** (값은 Secret Manager, 항상 최신 버전) |
| `infra/cloudrun/web.build-args` | 웹 빌드 때 코드에 박히는 공개값 (`NEXT_PUBLIC_*`) |
| `infra/release.sh` | 릴리스 PR 머지 → 마이그레이션 → 배포 → 확인 → 태그 |

## 새 맥에서 처음

1. 도구: `brew install --cask google-cloud-sdk` · `brew install gh jq uv pnpm` · Docker Desktop
2. 로그인: `gcloud auth login` → `gcloud config set project todaylaw` · `gh auth login`
3. 저장소: `gh repo clone kjungit/todaylaw` 후 `api/`·`web/` 의존성 설치 (DEVELOPMENT.md)
4. 로컬 개발용 `.env` 는 `.env.example` 를 복사해 채운다 — **운영 값은 넣지 않는다**
5. 배포: `bash infra/release.sh <버전> <릴리스 PR>`

## 비밀값 다루기 (값은 화면 · 채팅 · 명령 기록에 남기지 않는다)

```bash
gcloud secrets list                                   # 이름 목록
gcloud secrets versions access latest --secret NAME   # 꺼내 보기 (필요할 때만)
printf %s "새 값" | gcloud secrets versions add NAME --data-file=-   # 바꾸기 — 아래처럼 파일에서 넣는 게 안전
gcloud secrets versions add NAME --data-file=/path/to/file
```

바꾼 값은 **새 리비전**부터 읽는다: 해당 서비스를 다시 배포하거나
`gcloud run services update todaylaw-api --region asia-northeast3 --update-labels rotated=$(date +%s)`.
배치는 `gcloud run jobs update todaylaw-batch --region asia-northeast3 --update-labels rotated=$(date +%s)`.
되돌리기는 이전 버전을 다시 `versions add` 하거나 `versions disable` 로 잘못된 버전을 끈다.
