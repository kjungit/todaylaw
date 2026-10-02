# API 응답 데이터 예제 & DB 매핑

> 법제처 부분은 **공식 활용가이드에서 확인한 확정 스펙**입니다.
> 국회 부분은 인증키 발급 전이라 **구조 추정**이 포함되어 있으니, 발급 후 필드명 대조가 필요합니다.

---

## 1. 법제처 — 법령 목록 조회 (확정 스펙)

### target 선택: `law` vs `eflaw`

| target | 성격 | 우리 서비스 |
|---|---|---|
| `law` | 현행법령 목록 | 일반 조회 |
| **`eflaw`** | **시행일 법령 목록** | ✅ **메인 컨텐츠에 더 적합** |

`eflaw`는 시행일 기준으로 구성된 전용 엔드포인트입니다. 두 target 모두 `efYd` 범위 검색을 지원하므로,
**인증키 발급 후 같은 날짜 범위로 양쪽을 호출해 결과 차이를 비교한 뒤 확정**하세요. (08번 검증 항목)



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
| 매핑하지 않은 나머지 필드 | `law_versions.raw_extra` (JSONB) — 전체 원본은 저장하지 않음 (Supabase 용량) |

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
신구법 API 응답 ──▶ 변경된 조문만 → law_article_diffs
법령 본문 응답   ──▶ 메타데이터만 보강. 전체 조문은 저장하지 않음
```

자연어 검색/RAG를 하지 않기로 했으므로 전체 조문을 색인할 이유가 없습니다.
조문이 실제로 쓰이는 곳은 **상세 화면의 개정 전/후 비교표** 하나뿐이고, 거기 필요한 건 2~3개 조문입니다.

### 이 응답에서 쓰는 것
- `개정문` → 신구법 데이터가 없을 때의 폴백(`law_article_diffs.source='raw'`, `raw_clause`)
- 그 외 메타데이터 보강. **전체 조문은 저장하지 않습니다.**

> **주의**: 조문은 `제3조의2` 같은 가지번호가 있고 항/호/목이 중첩 배열입니다. 평문화(flatten) 규칙을 파서에 명시하세요.
> **호출량**: 본문 조회는 법령 1건당 1회이고 범위 조회로 묶을 수 없습니다. 개정 전/후는 신구법 API(2-5절)가 제공하므로 **이전 버전 본문은 조회하지 않습니다.**

---

## 2-5. 법제처 — 신구법 비교 API ★ 비교표의 핵심 소스

**개정 전/후 조문을 법제처가 직접 제공합니다. 개정문을 우리가 파싱할 필요가 없습니다.**

### 목록 조회
```
GET http://www.law.go.kr/DRF/lawSearch.do
  ?OC={키}&target=oldAndNew&type=JSON
  &efYd=20260901~20260930     ← 시행일 범위 검색 지원
  &sort=efasc
  &display=100
```

요청 파라미터가 현행법령 목록과 동일합니다: `efYd`, `ancYd`, `rrClsCd`, `org`, `knd`, `display`(max 100), `page`, `sort`.

**응답 필드**
```
신구법 일련번호 / 현행연혁구분 / 신구법명 / 신구법ID
공포일자 / 공포번호 / 제개정구분명
소관부처코드 / 소관부처명 / 법령구분명 / 시행일자
신구법 상세링크
resultCode (성공 00 / 실패 01)
```

### 본문 조회
```
GET http://www.law.go.kr/DRF/lawService.do
  ?OC={키}&target=oldAndNew&MST={신구법일련번호}&type=JSON
```

> ✅ **2026-10 실응답으로 확인** — 키는 `ID` 가 아니라 **`MST`** 입니다 (신구법일련번호 = 새 버전의 법령일련번호).
> `ID` 로 부르면 `{"Law": "일치하는 신구법 없습니다."}` 가 옵니다.

응답에 **구조문목록**과 **신조문목록**이 평행으로 들어오고, 변경된 부분이 강조 표시됩니다.

```
OldAndNewService
├ 구조문_기본정보 / 신조문_기본정보   법령ID · 법령일련번호 · 법종구분 · 시행일자 · 공포번호 · 현행여부 …
├ 구조문목록.조문[]   { "content": "...", "no": "1" }
├ 신조문목록.조문[]   〃 (같은 순서로 평행)
└ 신구법존재여부      데이터가 없을 때만 'N' 으로 오고, 이때 조문목록은 아예 없음
```

**행의 실제 모양** (파서 `api/app/parsers/old_and_new.py` 가 처리)
| 표기 | 의미 | 처리 |
|---|---|---|
| 행 단위가 **항·호** | `제8조(…) ① …` 다음 행이 `② …`, `1. …` | 머리 없는 행은 위의 조·항을 이어받아 `제8조제2항제1호` 라벨 |
| `<P>…</P>` | 바뀐 부분 강조 | 태그 제거 |
| 구조문 `<P><신  설></P>` | 신설 | `change_type=insert`, 개정 전 없음 |
| 신조문 `<P><삭  제></P>` | 삭제 | `change_type=delete`, 개정 후 없음 |
| `(생  략)` ↔ `(현행과 같음)` | 이 부분은 그대로 | 바뀐 행이 아니므로 제외 |

### ⚠️ 그대로 믿으면 안 되는 점 3가지

**1. 법제처 스스로 "참고용"이라고 명시합니다.**
> 국가법령정보센터 안내: 신구법 비교는 시스템으로 자동 생성한 것이므로 참고용으로만 이용하고, 정확한 개정내용은 제·개정이유(제·개정문) 또는 관보를 확인할 것.

→ 우리 화면의 비교표에도 **동일 취지의 고지가 필요**합니다.

**2. 공포 단위 서비스입니다.**
> "신구법 비교는 공포단위 서비스입니다"

우리 서비스는 **시행일 기준**이라 1:1 매핑이 아닐 수 있습니다. 공포 1건이 시행일 여러 개로 쪼개지는 경우(부칙에서 조항별로 시행일을 다르게 정하는 경우)가 있습니다.

**3. 없는 경우가 있습니다.**
`신구법 존재여부 = N`인 법령이 존재합니다. 전건 커버가 아니므로 폴백이 필요합니다.

### DB 매핑 (`law_article_diffs`)
| 출처 | 컬럼 |
|---|---|
| 조문 위치 | `article_no` (예: `제43조제2항`) |
| 조문제목 | `article_title` |
| 구조문 | `before_text` |
| 신조문 | `after_text` |
| 신설·변경·삭제 | `change_type` |
| 신구법일련번호 | `old_and_new_seq` |
| 출처 | `source` (`api` / `parsed` / `raw`) |
| (폴백 시) 개정문 원문 | `raw_clause` |

### 폴백 전략
```
1순위  신구법 API          → law_article_diffs (source='api')
2순위  개정문 직접 파싱     → source='parsed'   (커버리지 측정 후 도입 결정)
3순위  개정문 원문만 노출   → source='raw'
4순위  비교표 생략, AI 해설만
```

### 관련 API (참고)
- `target=lsStmd` 법령 체계도 — 상하위법(법률/시행령/시행규칙) 관계를 제공. **모법-하위법령 매칭에 활용 가능** (법령명 접두사 매칭보다 정확할 수 있으므로 검증 필요)
- `target=admrulOldAndNew` 행정규칙 신구법 비교
- 3단 비교 (구법/현행법/신법) API도 별도 존재

---

## 3. 국회 — 의안 (2026-10-02 실호출로 확정)

```
GET https://open.assembly.go.kr/portal/openapi/{서비스코드}?KEY={인증키}&Type=json&...
```

| 용도 | 서비스코드 | 필수 인자 | 비고 |
|---|---|---|---|
| **목록** | `TVBPMBILL11` (의안정보 통합) | `AGE`(대수) | 의원·위원장·정부 발의 전부. 발의일 **내림차순**, `pSize` 최대 1,000 |
| 제안이유 | `BPMBILLSUMMARY` | `BILL_NO` | `SUMMARY` 한 필드. 맨 앞 "제안이유 및 주요내용" 제목은 뗀다 |
| 발의자 명단 | `BILLINFOPPSR` | `BILL_ID` | 의원 발의만. `REP_DIV="대표발의"`, 정당 `PPSR_POLY_NM`, 의원코드 `NASS_CD` |
| (참고) 의원 발의만 | `nzmimeepazxkubdpn` | `AGE` | `RST_PROPOSER`·`PUBL_PROPOSER`(이름 쉼표) 포함. 정부안이 빠져서 목록으로 쓰지 않음 |
| (참고) 상세 | `BILLINFODETAIL` | `BILL_ID` | 위원회·법사위·본회의·정부이송·공포 날짜 |

### 실제로 확인한 것 (추정과 달랐던 부분 ⚠️)
1. ⚠️ **발의일 필터가 없다.** `PROPOSE_DT=2026-09-15` · `20260915` 둘 다 무시되고 전체가 온다.
   → 내림차순 목록을 넘기다 기준일보다 오래된 건이 나오는 페이지에서 멈춘다 (기본 최근 14일 = 1페이지).
2. ⚠️ **에러·데이터 없음은 껍데기 없이** `{"RESULT": {"CODE": "INFO-200", ...}}` 만 온다. HTTP 200 은 동일.
3. ⚠️ `BILL_ID` 는 34자(`PRC_N2M6K0K9S1T7R1S4Q4O4P3X3Y2W2W8`). 컬럼을 50자로.
4. ⚠️ curl 기본 User-Agent 는 `Bad Request.` 로 막힌다 (httpx 기본값은 통과).
5. `AGE` 없이 부르면 `ERROR-300 필수 값 누락`.
6. 목록 필드: `BILL_ID, BILL_NO, AGE, BILL_NAME, PROPOSER("홍길동의원 등 11인"/"정부"/"○○위원장"), PROPOSER_KIND,
   PROPOSE_DT, CURR_COMMITTEE, COMMITTEE_DT, LINK_URL, CMT_*(소관위), LAW_*(법사위), PROC_RESULT_CD, PROC_DT, PASS_GUBUN`

실측 규모: 22대 21,175건, 최근 2주 287건(의원 248 · 위원장 36 · 정부 3). 첫 적재 2분 45초, 이후 매일은 새 의안 × 2회 추가 호출.
지난 의안의 상태 변화는 주 1회 `bill_refresh`(전체 목록 22회 호출, 2분 25초)로 반영한다.

### DB 매핑
| API 필드 | 컬럼 |
|---|---|
| BILL_ID | `bills.bill_id` (varchar 50) |
| BILL_NO | `bills.bill_no` |
| BILL_NAME | `bills.name` |
| PROPOSE_DT | `bills.propose_date` (DATE) |
| CURR_COMMITTEE / COMMITTEE_DT | `bills.committee` / `committee_date` |
| PROC_RESULT_CD | `bills.raw_proc_result` + 매핑 → `bills.status` |
| PROC_DT | `bills.proc_date` |
| LINK_URL | `bills.bill_url` |
| PROPOSER / PROPOSER_KIND | `bills.proposer` / `proposer_kind` (명단이 없을 때 표시) |
| BPMBILLSUMMARY.SUMMARY | `bills.proposal_reason` (없는 의안만 조회) |
| BILLINFOPPSR 행 | `bill_proposers` (없는 의안만 조회) |

### 처리결과 → status 매핑 (확정)
실측 값(22대 전체 21,175건, `bill_refresh`): 계류 14,808 · 대안반영폐기 4,419 · 원안/수정가결 1,734 · 철회 168 · 수정안반영폐기 39 · 임기만료폐기 4 · 부결 3.

| 원본 `PROC_RESULT_CD` | `bill_status` |
|---|---|
| 원안가결 / 수정가결 | `passed` |
| 부결 | `rejected` |
| 대안반영폐기 / 수정안반영폐기 | `alternative` |
| 임기만료폐기 / 폐기 | `discarded` |
| 철회 | `withdrawn` |
| 빈 값 + 법사위 회부일(`LAW_SUBMIT_DT`) 있음 | `in_legislation` |
| 빈 값 + 소관위 있음 | `in_committee` |
| 빈 값 + 소관위 없음 | `received` |
| 그 외 | `unknown` + raw 보존 |

---|---|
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
