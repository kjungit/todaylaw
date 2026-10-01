# API 응답 데이터 예제 & DB 매핑

> 법제처 부분은 **공식 활용가이드에서 확인한 확정 스펙**입니다.
> 국회 부분은 인증키 발급 전이라 **구조 추정**이 포함되어 있으니, 발급 후 필드명 대조가 필요합니다.

---

## 1. 법제처 — 현행법령 목록 조회 (확정 스펙)

### 요청
```
GET http://www.law.go.kr/DRF/lawSearch.do
  ?OC={인증키}
  &target=law
  &type=JSON
  &efYd=20260901~20260930     ← 시행일자 범위 (우리 서비스 핵심)
  &sort=efasc                 ← 시행일자 오름차순
  &display=100                ← 페이지당 최대 100건
  &page=1
```

### ★ 핵심 발견: 시행일 범위 조회가 API 레벨에서 지원됨
| 파라미터 | 형식 | 용도 |
|---|---|---|
| `efYd` | `20090101~20090130` | **시행일자 범위 검색** |
| `ancYd` | `20090101~20090130` | 공포일자 범위 검색 |
| `sort` | `efasc` / `efdes` | 시행일자 오름/내림차순 |
| `rrClsCd` | 코드값 | 제개정 종류 필터 |
| `org` | 소관부처코드 | 부처별 필터 |
| `display` | max 100 | 페이지당 건수 |

→ 전체를 받아 앱단에서 거를 필요가 없습니다. **"이번달 시행" = 한 번의 호출**로 끝납니다.
→ Phase 0 최우선 리스크였던 백필 호출량 문제가 크게 완화됨.

### 제개정 구분 코드 (rrClsCd) — 확정
| 코드 | 의미 |
|---|---|
| 300201 | 제정 |
| 300202 | 일부개정 |
| 300203 | 전부개정 |
| 300204 | 폐지 |
| 300205 | 폐지제정 |
| 300206 | 일괄개정 |
| 300207 | 일괄폐지 |
| 300208 | 기타 |
| 300209 | 타법개정 |
| 300210 | 타법폐지 |

> **schema.sql 수정 필요**: 현재 `revision_type` ENUM에 '폐지제정', '일괄개정', '일괄폐지', '타법개정', '타법폐지'가 빠져 있음. 위 10종으로 확장할 것.

### 응답 필드 (공식 문서 기준)
```
target, 키워드, section, totalCnt, page
law id           결과 번호
법령일련번호      int
현행연혁코드      string
법령명한글        string
법령약칭명        string
법령ID           int
공포일자          int      (YYYYMMDD)
공포번호          int
제개정구분명      string
소관부처명        string
소관부처코드      int
법령구분명        string
공동부령구분      string
시행일자          int      (YYYYMMDD)  ★
자법타법여부      string
법령상세링크      string
```

### 응답 형태 (JSON, 구조 예시)
```json
{
  "LawSearch": {
    "target": "law",
    "totalCnt": "37",
    "page": "1",
    "law": [
      {
        "id": "1",
        "법령일련번호": "263184",
        "현행연혁코드": "현행",
        "법령명한글": "자동차관리법",
        "법령약칭명": "",
        "법령ID": "001766",
        "공포일자": "20250114",
        "공포번호": "20702",
        "제개정구분명": "일부개정",
        "소관부처명": "국토교통부",
        "소관부처코드": "1613000",
        "법령구분명": "법률",
        "시행일자": "20260115",
        "자법타법여부": "",
        "법령상세링크": "/DRF/lawService.do?OC=test&target=law&MST=263184&type=HTML"
      }
    ]
  }
}
```

> **주의 1**: 모든 값이 **문자열로 내려옵니다.** 공포일자/시행일자가 `int`로 문서화돼 있지만 JSON에서는 문자열. 반드시 `DATE`로 파싱해서 저장.
> **주의 2**: `법령상세링크`에 `OC=test`가 그대로 박혀 나올 수 있음. 사용자에게 노출할 링크는 **인증키를 제거하고 재구성**해야 함 (`https://www.law.go.kr/법령/{법령명}` 형태의 한글주소 사용 권장).
> **주의 3**: `법령약칭명`은 자주 빈 문자열. AI "쉬운 이름"의 폴백 로직 필요.

### DB 매핑
| API 필드 | 테이블.컬럼 |
|---|---|
| 법령ID | `laws.law_id` |
| 법령명한글 | `laws.name` |
| 법령약칭명 | `laws.short_name` |
| 법령구분명 | `laws.law_type` |
| 소관부처명/코드 | `laws.dept_name` / `laws.dept_code` |
| 법령일련번호 | `law_versions.serial_no` |
| **시행일자** | **`law_versions.effective_date`** (DATE 변환) |
| 공포일자 | `law_versions.promulgation_date` (DATE 변환) |
| 공포번호 | `law_versions.promulgation_no` |
| 제개정구분명 | `law_versions.revision_type` |
| 현행연혁코드 | `law_versions.is_current` ('현행' → true) |
| 전체 원본 | `law_versions.raw_payload` (JSONB) |

---

## 2. 법제처 — 법령 본문 조회 (조문)

```
GET http://www.law.go.kr/DRF/lawService.do
  ?OC={인증키}&target=law&MST={법령일련번호}&type=JSON
```

목록에서 얻은 `법령일련번호`(MST)로 본문을 조회하면 기본정보 + **조문 + 부칙 + 별표**가 내려옵니다.

응답 구조 (개략):
```json
{
  "법령": {
    "기본정보": { "법령명_한글": "...", "시행일자": "...", "소관부처": {...} },
    "조문": {
      "조문단위": [
        {
          "조문번호": "1",
          "조문제목": "목적",
          "조문내용": "제1조(목적) 이 법은 ...",
          "항": [ { "항번호": "①", "항내용": "..." } ]
        }
      ]
    },
    "부칙": {...},
    "별표": {...}
  }
}
```

### 처리 방식 — 전체 조문을 DB에 넣지 않습니다

```
본문 응답 ──┬─▶ S3에 원문 그대로 아카이빙 (전체 조문 보존)
            │
            └─▶ 개정된 조문만 추출 → law_article_diffs
```

자연어 검색/RAG를 하지 않기로 했으므로 전체 조문을 색인할 이유가 없습니다.
조문이 실제로 쓰이는 곳은 **상세 화면의 개정 전/후 비교표** 하나뿐이고, 거기 필요한 건 2~3개 조문입니다.

### DB 매핑 (`law_article_diffs`)
| 출처 | 컬럼 |
|---|---|
| 개정문에서 파싱한 조문 위치 | `article_no` (예: `제43조제2항`) |
| 조문제목 | `article_title` |
| **이전 버전** 조문 본문 | `before_text` |
| 이번 버전 조문 본문 | `after_text` |
| 개정/신설/삭제 구분 | `change_type` |
| 개정문 원문 | `raw_clause` (파싱 실패 시 그대로 노출) |
| 파싱 신뢰도 | `parse_confidence` (낮으면 비교표 숨김) |

> **주의 1**: 조문은 `제3조의2` 같은 가지번호가 있고 항/호/목이 중첩 배열입니다. 평문화(flatten) 규칙을 파서에 명시하세요.
> **주의 2**: `before_text`를 채우려면 **이전 버전 본문도 조회**해야 합니다. 즉 개정 법령 1건당 본문 API 2회.
> **호출량**: 본문 조회는 법령 1건당 1회이고 범위 조회로 묶을 수 없습니다. 초기 백필은 분할 실행이 필요합니다.

---

## 3. 국회 — 의안 목록 (구조 추정, 발급 후 검증 필요)

```
GET https://open.assembly.go.kr/portal/openapi/{서비스명}
  ?KEY={인증키}&Type=json&pIndex=1&pSize=100
  &PROPOSE_DT=2026-08-30
```

열린국회정보 API의 공통 응답 껍데기:
```json
{
  "서비스명": [
    { "head": [
        { "list_total_count": 1234 },
        { "RESULT": { "CODE": "INFO-000", "MESSAGE": "정상 처리되었습니다." } }
    ]},
    { "row": [
        {
          "BILL_ID": "PRC_A2B...",
          "BILL_NO": "2201234",
          "BILL_NAME": "주택임대차보호법 일부개정법률안",
          "PROPOSER": "홍길동의원 등 10인",
          "PROPOSE_DT": "2026-08-30",
          "COMMITTEE": "법제사법위원회",
          "PROC_RESULT": "원안가결",
          "PROC_DT": "2026-09-15",
          "DETAIL_LINK": "https://likms.assembly.go.kr/bill/billDetail.do?billId=..."
        }
    ]}
  ]
}
```

> **응답 껍데기가 특이합니다**: 최상위가 배열이고 `[0]`이 head, `[1]`이 row입니다. 일반적인 `{data: [...]}` 구조가 아니라 파서를 따로 짜야 합니다.
> **에러도 200으로 옵니다**: `RESULT.CODE`가 `INFO-000`이 아니면 실패입니다. HTTP 상태코드만 보면 안 됩니다. (예: `INFO-200` 해당 데이터 없음)

### 반드시 확인해야 할 것 (인증키 발급 직후)
1. 정확한 서비스명(엔드포인트 경로) — API마다 다름
2. `PROPOSE_DT` 날짜 형식이 `2026-08-30`인지 `20260830`인지
3. 발의일 **범위** 조회가 되는지, 단일 날짜만 되는지 (법제처 `efYd`처럼 범위가 되면 백필이 쉬워짐)
4. `PROC_RESULT` 실제 값 목록 전체
5. 대표/공동 발의자 구분을 위한 별도 API의 필드명

### DB 매핑
| API 필드 | 컬럼 |
|---|---|
| BILL_ID | `bills.bill_id` |
| BILL_NO | `bills.bill_no` |
| BILL_NAME | `bills.name` |
| PROPOSE_DT | `bills.propose_date` (DATE) |
| COMMITTEE | `bills.committee` |
| PROC_RESULT | `bills.raw_proc_result` + 매핑 → `bills.status` |
| PROC_DT | `bills.proc_date` |
| DETAIL_LINK | `bills.bill_url` |

### 처리결과 → status 매핑 (초안, 실제 값 확인 후 확정)
| 원본 문자열(추정) | `bill_status` |
|---|---|
| 원안가결 / 수정가결 | `passed` |
| 부결 | `rejected` |
| 대안반영폐기 | `alternative` |
| 임기만료폐기 / 폐기 | `discarded` |
| 철회 | `withdrawn` |
| 공포 | `promulgated` |
| (빈 값 = 계류중) | `in_committee` |
| 그 외 | `unknown` + raw 보존 |

---

## 4. AI 요약 입출력 예시

### 입력 (법령 기준)
```
법령명: 자동차관리법
제개정: 일부개정
시행일: 2026-01-15
소관부처: 국토교통부
조문: 제1조(목적) 이 법은 자동차를 효율적으로 관리하고 ...
```

### 출력 (JSON 강제)
```json
{
  "easy_name": "자동차 정기검사 기준 완화법",
  "one_liner": "노후 자동차의 정기검사 주기가 늘어납니다.",
  "summary": "기존에는 ○년마다 받아야 했던 검사를 ..."
}
```

`ai_summaries` 테이블에 그대로 저장. **시행일·처리상태는 여기 넣지 않습니다** — 원본 테이블 값을 화면에서 직접 읽습니다.

---

## 5. 최종 화면 데이터 형태

```json
{
  "date": "2026-09-01",
  "effective_today": [
    {
      "type": "law",
      "id": "001766",
      "official_name": "자동차관리법",
      "easy_name": "자동차 정기검사 기준 완화법",
      "one_liner": "노후 자동차의 정기검사 주기가 늘어납니다.",
      "revision_type": "일부개정",
      "dept": "국토교통부",
      "effective_date": "2026-09-01",
      "source_url": "https://www.law.go.kr/법령/자동차관리법",
      "reactions": { "likes": 128, "dislikes": 34 }
    }
  ]
}
```
- `official_name`(사실) 과 `easy_name`(AI 생성)을 **필드로 분리**해서 내려줍니다. 프론트에서 AI 생성물에만 면책 표기를 붙이기 위함입니다.

---

## 6. 이번 조사로 바뀐 것

| 항목 | 이전 가정 | 확인 결과 |
|---|---|---|
| 시행일 범위 조회 | 지원 여부 불명 (최대 리스크) | **`efYd`로 지원 확정** → 리스크 해소 |
| 제개정 구분 | 5종 추정 | **10종 확정** → schema.sql ENUM 수정 필요 |
| 목록 조회 백필 | 전체 순회 필요 우려 | 범위+정렬로 효율적 수집 가능 |
| 본문(조문) 백필 | - | 법령 1건당 1회, **여전히 분할 실행 필요** |
| 응답 타입 | int로 문서화 | 실제로는 문자열 → 파싱 필수 |
