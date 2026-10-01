-- =====================================================================
-- 법률 정보 큐레이션 서비스 — DB 스키마 (PostgreSQL 16+)
-- 기준: 기획서 v2 (검색/RAG 제외, 날짜 기반 큐레이션)
-- =====================================================================

-- ---------------------------------------------------------------------
-- 공통 ENUM
-- ---------------------------------------------------------------------

-- 반응/요약이 붙는 대상 구분 (의안 vs 법령)
CREATE TYPE item_type AS ENUM ('bill', 'law');

-- 법령 제개정 구분 (법제처 rrClsCd 코드 300201~300210 기준 — 공식 문서 확인 완료)
CREATE TYPE revision_type AS ENUM (
    '제정',      -- 300201
    '일부개정',  -- 300202
    '전부개정',  -- 300203
    '폐지',      -- 300204
    '폐지제정',  -- 300205
    '일괄개정',  -- 300206
    '일괄폐지',  -- 300207
    '기타',      -- 300208
    '타법개정',  -- 300209
    '타법폐지'   -- 300210
);

-- 내부 정규화된 의안 처리상태
-- 국회 API의 원본 문자열은 raw_proc_result에 그대로 보존하고,
-- 화면 표기/필터용으로만 이 enum을 사용한다.
CREATE TYPE bill_status AS ENUM (
    'received',        -- 접수
    'in_committee',    -- 위원회 심사중
    'in_legislation',  -- 법사위 체계자구심사
    'passed',          -- 가결(원안/수정)
    'rejected',        -- 부결
    'alternative',     -- 대안반영폐기 (다른 법안에 흡수 — '실패'가 아님)
    'discarded',       -- 폐기
    'withdrawn',       -- 철회
    'promulgated',     -- 공포
    'unknown'          -- 매핑 실패 (raw값 확인 필요)
);


-- ---------------------------------------------------------------------
-- 1. 법령 (법제처)
-- ---------------------------------------------------------------------

-- 법령 마스터: 법령ID 기준 1행. 이름이 바뀌어도 동일 법령으로 추적.
CREATE TABLE laws (
    law_id          VARCHAR(20)  PRIMARY KEY,        -- 법제처 법령ID
    name            TEXT         NOT NULL,           -- 법령명한글 (최신 버전 기준)
    short_name      TEXT,                            -- 법령약칭명
    law_type        VARCHAR(50),                     -- 법령구분명 (법률/시행령/시행규칙)
    dept_code       VARCHAR(20),                     -- 소관부처코드
    dept_name       VARCHAR(100),                    -- 소관부처명
    detail_url      TEXT,                            -- 법령상세링크 (원문 보기)
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX idx_laws_dept ON laws (dept_code);

COMMENT ON TABLE laws IS '법령 마스터. 버전 무관 불변 식별자.';


-- 법령 버전 이력: 개정될 때마다 새 행 추가 (덮어쓰기 절대 금지)
CREATE TABLE law_versions (
    id                  BIGSERIAL    PRIMARY KEY,
    law_id              VARCHAR(20)  NOT NULL REFERENCES laws(law_id) ON DELETE CASCADE,
    serial_no           VARCHAR(20),                 -- 법령일련번호 (버전 식별)
    effective_date      DATE         NOT NULL,       -- 시행일자  ★ 메인 컨텐츠 핵심
    promulgation_date   DATE,                        -- 공포일자
    promulgation_no     VARCHAR(30),                 -- 공포번호
    revision_type       revision_type,               -- 제개정구분명
    is_current          BOOLEAN      NOT NULL DEFAULT false, -- 현행 여부
    -- 이 버전이 유효한 종료일. 다음 개정 버전의 effective_date - 1일.
    -- 최신 버전이면 NULL (무기한).
    expiry_date         DATE,
    -- [Supabase 무료 500MB 대응] 전체 원본이 아니라 '파싱 못 한 필드'만 보관.
    -- API 스키마가 바뀌었을 때 추적용. 전체 응답을 넣으면 용량이 빠르게 찬다.
    -- 무료 티어를 벗어나면 전체 보관으로 바꿔도 됨.
    raw_extra           JSONB,
    -- 텔레그램 채널 큐레이션
    -- 하루 시행 건수가 수십 건이고 대부분이 시행령·규칙이라, 관리자가 고른 것만 개별 포스팅한다.
    is_featured         BOOLEAN      NOT NULL DEFAULT false,  -- 관리자가 선별
    featured_at         TIMESTAMPTZ,                 -- 선별 시각
    posted_at           TIMESTAMPTZ,                 -- 실제 채널 발송 시각 (중복 발송 방지)
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT uq_law_version UNIQUE (law_id, effective_date)
);

-- ★ 가장 중요한 인덱스: "오늘/이번달/다음달 시행" 조회의 전부
CREATE INDEX idx_law_versions_effective ON law_versions (effective_date DESC);
CREATE INDEX idx_law_versions_law ON law_versions (law_id, effective_date DESC);
CREATE INDEX idx_law_versions_current ON law_versions (effective_date) WHERE is_current;
-- 선별됐지만 아직 발송 안 된 건 (텔레그램 큐)
CREATE INDEX idx_law_versions_pending_post ON law_versions (effective_date)
    WHERE is_featured AND posted_at IS NULL;

COMMENT ON COLUMN law_versions.effective_date IS
    'API는 YYYYMMDD 문자열로 주지만 반드시 DATE로 변환 저장. 문자열이면 범위 인덱스가 동작하지 않음.';


-- 모법 ↔ 하위법령 관계 (자동차관리법 ← 자동차관리법 시행령 ← 시행규칙)
--
-- [왜 필요한가]
--   · 법률/시행령/시행규칙은 별개 문서이고 각자 다른 시행일을 가진다.
--     예) 자동차관리법 9/1 시행, 자동차관리법 시행령 9/15 시행
--   · 목록은 각자 시행일에 뜨되, 상세 페이지에서 서로를 가리켜야 맥락이 생긴다.
--   · AI 요약 시 하위법령은 모법 정보를 함께 넣어야 의미 있는 해설이 나온다.
--
-- [매칭 규칙]
--   법령명 접두사 기반. "자동차관리법 시행령" → "자동차관리법"
--   접두사가 laws.name과 '정확히' 일치할 때만 연결 (보수적).
--   '자동차손해배상 보장법'처럼 유사명이 섞이므로 부분일치는 금지.
CREATE TABLE law_hierarchy (
    id              BIGSERIAL    PRIMARY KEY,
    parent_law_id   VARCHAR(20)  NOT NULL REFERENCES laws(law_id) ON DELETE CASCADE,
    child_law_id    VARCHAR(20)  NOT NULL REFERENCES laws(law_id) ON DELETE CASCADE,
    -- 'enforcement_decree'(시행령) | 'enforcement_rule'(시행규칙) | 'other'
    relation        VARCHAR(30)  NOT NULL,
    match_method    VARCHAR(20)  NOT NULL DEFAULT 'name_prefix',  -- name_prefix | manual
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT uq_hierarchy UNIQUE (parent_law_id, child_law_id),
    CONSTRAINT chk_not_self CHECK (parent_law_id <> child_law_id)
);

CREATE INDEX idx_hierarchy_parent ON law_hierarchy (parent_law_id);
CREATE INDEX idx_hierarchy_child  ON law_hierarchy (child_law_id);

COMMENT ON TABLE law_hierarchy IS
    '모법-하위법령 관계. 화면에서는 날짜별로 따로 노출하고, 상세에서 양방향 링크로 연결.';


-- 개정 조문 diff (개정 전/후 비교표)
--
-- [데이터 출처] 법제처 신구법 비교 API (lawService.do?target=oldAndNew)
--   · 개정 전/후 조문을 법제처가 직접 제공한다. 개정문을 우리가 파싱하지 않는다.
--   · 응답에 구조문목록 / 신조문목록이 평행으로 들어옴
--
-- [주의]
--   · 법제처가 "시스템 자동 생성이며 참고용"이라고 명시 → 화면에 동일 취지 고지 필요
--   · 신구법 비교는 '공포 단위' 서비스. 우리는 '시행일 기준'이라 1:1이 아닐 수 있음
--   · 신구법 데이터가 없는 법령이 존재 (존재여부 = N) → 폴백 필요
--
-- [전체 조문은 저장하지 않음]
--   자연어 검색/RAG를 하지 않으므로 전체 조문 색인이 불필요.
--   화면에서 쓰는 건 변경된 조문뿐이다.
CREATE TABLE law_article_diffs (
    id                BIGSERIAL    PRIMARY KEY,
    law_version_id    BIGINT       NOT NULL REFERENCES law_versions(id) ON DELETE CASCADE,
    article_no        VARCHAR(30)  NOT NULL,         -- 조문번호 (예: '제43조제2항')
    article_title     TEXT,                          -- 조문제목 (있으면)
    before_text       TEXT,                          -- 개정 전 (신설이면 NULL)
    after_text        TEXT,                          -- 개정 후 (삭제면 NULL)
    change_type       VARCHAR(10)  NOT NULL,         -- 'amend' | 'insert' | 'delete'
    -- 신구법 API의 신구법일련번호. 출처 추적 및 재조회용.
    old_and_new_seq   VARCHAR(20),
    -- 신구법 API가 없어 폴백한 경우, 개정문 원문을 그대로 보관해 화면에 노출.
    raw_clause        TEXT,
    -- 'api'(신구법 API) | 'parsed'(개정문 직접 파싱) | 'raw'(원문만)
    source            VARCHAR(10)  NOT NULL DEFAULT 'api',
    ordering          INTEGER      NOT NULL DEFAULT 0,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT uq_article_diff UNIQUE (law_version_id, article_no),
    CONSTRAINT chk_change_type CHECK (change_type IN ('amend', 'insert', 'delete')),
    CONSTRAINT chk_source CHECK (source IN ('api', 'parsed', 'raw')),
    -- 개정이면 전/후가 모두 있어야 하고, 신설은 after만, 삭제는 before만 있어야 한다.
    -- 단 source='raw'(신구법 데이터 없음 → 개정문 원문만 보관)는 전/후 본문이 없으므로 제외.
    CONSTRAINT chk_diff_text CHECK (
        source = 'raw' OR
        (change_type = 'amend'  AND before_text IS NOT NULL AND after_text IS NOT NULL) OR
        (change_type = 'insert' AND before_text IS NULL     AND after_text IS NOT NULL) OR
        (change_type = 'delete' AND before_text IS NOT NULL AND after_text IS NULL)
    )
);

CREATE INDEX idx_article_diffs_version ON law_article_diffs (law_version_id, ordering);

COMMENT ON TABLE law_article_diffs IS
    '개정으로 변경된 조문만 저장. 출처는 법제처 신구법 API, 없으면 개정문 원문(raw). 전체 조문은 저장하지 않음.';


-- ---------------------------------------------------------------------
-- 2. 의안 (국회)
-- ---------------------------------------------------------------------

CREATE TABLE bills (
    bill_id           VARCHAR(30)  PRIMARY KEY,      -- BILL_ID
    bill_no           VARCHAR(30),                   -- BILL_NO (의안번호)
    name              TEXT         NOT NULL,         -- BILL_NAME
    assembly_term     INTEGER,                       -- 대수 (예: 22)
    propose_date      DATE         NOT NULL,         -- PROPOSE_DT  ★ "오늘 발의" 핵심
    committee         VARCHAR(200),                  -- 소관위원회
    committee_date    DATE,                          -- 위원회 회부일
    proc_date         DATE,                          -- 처리일
    status            bill_status  NOT NULL DEFAULT 'unknown',
    raw_proc_result   TEXT,                          -- API 원본 처리결과 문자열 (보존)
    bill_url          TEXT,                          -- 의안 원문 링크
    proposal_reason   TEXT,                          -- 제안이유 및 주요내용
    raw_extra         JSONB,                         -- 파싱 못 한 필드만 (용량 절약)
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ★ "오늘 발의된 법안" 조회
CREATE INDEX idx_bills_propose_date ON bills (propose_date DESC);
CREATE INDEX idx_bills_status ON bills (status);
CREATE INDEX idx_bills_committee ON bills (committee);


-- 발의자 (대표/공동 구분은 '국회의원 발의법률안 API'에서만 얻을 수 있음)
CREATE TABLE bill_proposers (
    id            BIGSERIAL    PRIMARY KEY,
    bill_id       VARCHAR(30)  NOT NULL REFERENCES bills(bill_id) ON DELETE CASCADE,
    member_name   VARCHAR(100) NOT NULL,
    member_id     VARCHAR(30),                       -- 국회의원 식별자 (있으면)
    party         VARCHAR(100),
    is_primary    BOOLEAN      NOT NULL DEFAULT false, -- 대표발의자 여부
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT uq_bill_proposer UNIQUE (bill_id, member_name, is_primary)
);

CREATE INDEX idx_proposers_bill ON bill_proposers (bill_id);
CREATE INDEX idx_proposers_primary ON bill_proposers (bill_id) WHERE is_primary;


-- 처리상태 변경 이력 (상태가 바뀔 때만 append)
CREATE TABLE bill_status_log (
    id           BIGSERIAL    PRIMARY KEY,
    bill_id      VARCHAR(30)  NOT NULL REFERENCES bills(bill_id) ON DELETE CASCADE,
    status       bill_status  NOT NULL,
    raw_status   TEXT,
    changed_at   DATE,                               -- 국회 데이터 기준 변경일
    detected_at  TIMESTAMPTZ  NOT NULL DEFAULT now() -- 우리 배치가 감지한 시각
);

CREATE INDEX idx_status_log_bill ON bill_status_log (bill_id, detected_at DESC);


-- 의안 → 법령 연결 (가결된 법안이 어떤 법령으로 반영되었는지)
-- 두 API 간 정합성이 완벽하지 않으므로 매칭 신뢰도를 함께 저장한다.
CREATE TABLE bill_law_links (
    id           BIGSERIAL    PRIMARY KEY,
    bill_id      VARCHAR(30)  NOT NULL REFERENCES bills(bill_id) ON DELETE CASCADE,
    law_id       VARCHAR(20)  NOT NULL REFERENCES laws(law_id) ON DELETE CASCADE,
    match_type   VARCHAR(20)  NOT NULL,              -- 'exact' | 'name_match' | 'manual'
    confidence   NUMERIC(3,2),                       -- 0.00 ~ 1.00
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT uq_bill_law UNIQUE (bill_id, law_id)
);


-- ---------------------------------------------------------------------
-- 3. AI 요약 캐시
-- ---------------------------------------------------------------------

CREATE TABLE ai_summaries (
    id             BIGSERIAL   PRIMARY KEY,
    target_type    item_type   NOT NULL,
    target_id      VARCHAR(30) NOT NULL,
    easy_name      TEXT        NOT NULL,     -- 쉬운 이름 ("층간소음 기준 강화법")
    one_liner      TEXT        NOT NULL,     -- 한 줄 설명
    summary        TEXT        NOT NULL,     -- 본문 해설
    model          VARCHAR(50) NOT NULL,     -- 생성 모델명 (재생성 판단용)
    prompt_version VARCHAR(20) NOT NULL,     -- 프롬프트 버전 (개선 시 재생성 대상 식별)
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_summary UNIQUE (target_type, target_id, prompt_version)
);

CREATE INDEX idx_summaries_target ON ai_summaries (target_type, target_id);

COMMENT ON TABLE ai_summaries IS
    '배치로 1회 생성 후 캐싱. 사용자 요청 시 LLM 호출 없음.
     시행일/처리상태 등 사실관계는 여기 저장하지 않는다 — 원본 테이블 값을 그대로 노출.';


-- ---------------------------------------------------------------------
-- 4. 사용자 / 반응
-- ---------------------------------------------------------------------

CREATE TABLE users (
    id             UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    provider       VARCHAR(20)  NOT NULL,            -- 'kakao' | 'google'
    provider_uid   VARCHAR(100) NOT NULL,
    nickname       VARCHAR(100),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    last_login_at  TIMESTAMPTZ,

    CONSTRAINT uq_provider_uid UNIQUE (provider, provider_uid)
);


CREATE TABLE reactions (
    id            BIGSERIAL   PRIMARY KEY,
    target_type   item_type   NOT NULL,
    target_id     VARCHAR(30) NOT NULL,
    user_id       UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reaction      SMALLINT    NOT NULL CHECK (reaction IN (1, -1)),  -- 1=좋아요, -1=싫어요
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_reaction UNIQUE (target_type, target_id, user_id)   -- 1인 1표
);

CREATE INDEX idx_reactions_target ON reactions (target_type, target_id);
CREATE INDEX idx_reactions_user ON reactions (user_id, created_at DESC);


-- 반응 집계 (비정규화 — 매 조회마다 COUNT 하지 않기 위해)
CREATE TABLE reaction_counts (
    target_type   item_type   NOT NULL,
    target_id     VARCHAR(30) NOT NULL,
    likes         INTEGER     NOT NULL DEFAULT 0,
    dislikes      INTEGER     NOT NULL DEFAULT 0,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),

    PRIMARY KEY (target_type, target_id)
);


-- ---------------------------------------------------------------------
-- 5. 운영 (배치 모니터링 / 파싱 실패 격리)
-- ---------------------------------------------------------------------

-- 배치 실행 이력. "마지막 동기화 시각" 노출과 실패 알림의 근거.
CREATE TABLE sync_runs (
    id             BIGSERIAL    PRIMARY KEY,
    job_name       VARCHAR(50)  NOT NULL,      -- 'law_sync' | 'bill_sync' | 'ai_summary'
    started_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    status         VARCHAR(20)  NOT NULL DEFAULT 'running', -- running|success|failed|partial
    items_fetched  INTEGER      DEFAULT 0,
    items_upserted INTEGER      DEFAULT 0,
    items_failed   INTEGER      DEFAULT 0,
    error_message  TEXT,
    -- 백필 재개(resumable)를 위한 커서
    cursor_state   JSONB
);

CREATE INDEX idx_sync_runs_job ON sync_runs (job_name, started_at DESC);


-- 파싱 실패 항목 격리. 버리지 말고 모아뒀다가 재처리.
CREATE TABLE ingest_failures (
    id            BIGSERIAL    PRIMARY KEY,
    source        VARCHAR(30)  NOT NULL,       -- 'law_api' | 'assembly_api'
    source_id     VARCHAR(50),                 -- 법령ID / BILL_ID (알 수 있으면)
    raw_payload   TEXT         NOT NULL,       -- 원본 응답
    error_type    VARCHAR(50),
    error_message TEXT,
    resolved      BOOLEAN      NOT NULL DEFAULT false,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX idx_failures_unresolved ON ingest_failures (created_at DESC) WHERE NOT resolved;

COMMENT ON TABLE ingest_failures IS
    '파싱 실패 격리. raw_payload가 크므로 해결된 건은 주기적으로 삭제할 것
     (Supabase 무료 500MB 대응). 예: DELETE FROM ingest_failures
     WHERE resolved AND created_at < now() - interval ''30 days'';';


-- ---------------------------------------------------------------------
-- 6. 용량 관리 (Supabase 무료 티어 500MB 대응)
-- ---------------------------------------------------------------------
--
-- [현재 용량 전망]
--   시행예정 ~430건 + 매일 수십 건 누적. 전부 텍스트라 1건당 수 KB 수준.
--   조문 전문을 저장하지 않고 변경 조문만 담으므로 증가 속도가 느리다.
--   → 1년 이상 500MB 안에서 운영 가능할 것으로 예상 (실측 필요)
--
-- [용량을 잡아먹는 3대 요인과 대응]
--   1. raw_extra (JSONB)      → 전체 응답 대신 미파싱 필드만 저장
--   2. ingest_failures         → 해결된 건 30일 후 삭제
--   3. law_article_diffs       → 변경 조문만. 전문 저장 금지 (이미 반영)
--
-- [모니터링]
--   SELECT pg_size_pretty(pg_database_size(current_database()));
--   SELECT relname, pg_size_pretty(pg_total_relation_size(relid))
--   FROM pg_catalog.pg_statio_user_tables ORDER BY pg_total_relation_size(relid) DESC;
--
--   400MB 도달 시 알림 → Supabase Pro($25/월) 전환 또는 정리 작업
--
-- [주의] Supabase 무료는 7일 무활동 시 프로젝트가 정지된다.
--        우리는 매일 배치가 돌아 DB 활동이 발생하므로 해당 없음.
--        단, 배치가 멈추면 7일 후 DB도 정지되므로 배치 알림이 더 중요해진다.


-- ---------------------------------------------------------------------
-- 7. 메인 컨텐츠 조회 쿼리 (참고)
-- ---------------------------------------------------------------------

-- ① 오늘 발의된 법안
-- SELECT * FROM bills WHERE propose_date = CURRENT_DATE ORDER BY bill_no DESC;

-- ② 오늘부터 시행되는 법
-- SELECT l.name, l.dept_name, v.effective_date, v.revision_type, l.detail_url
-- FROM law_versions v JOIN laws l ON l.law_id = v.law_id
-- WHERE v.effective_date = CURRENT_DATE;

-- ③ 다음달 시행 예정
-- SELECT ... FROM law_versions v JOIN laws l ON l.law_id = v.law_id
-- WHERE v.effective_date >= date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'
--   AND v.effective_date <  date_trunc('month', CURRENT_DATE) + INTERVAL '2 month';

-- ④ 캘린더 히트맵 (월별 일자별 건수)
-- SELECT effective_date, COUNT(*) FROM law_versions
-- WHERE effective_date BETWEEN $1 AND $2 GROUP BY effective_date;


-- ---------------------------------------------------------------------
-- 8. updated_at 자동 갱신 트리거
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION set_updated_at() RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_laws_updated    BEFORE UPDATE ON laws
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_bills_updated   BEFORE UPDATE ON bills
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_reactions_updated BEFORE UPDATE ON reactions
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
