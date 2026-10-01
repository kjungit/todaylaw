"""신구법 비교 응답 파서. 필드명은 추정이므로, 판정 규칙(신설/삭제/무변경)을 고정해 둔다."""

from __future__ import annotations

from app.models.enums import ChangeType
from app.parsers.common import extra_fields
from app.parsers.old_and_new import parse_old_and_new_detail, parse_old_and_new_search


def _service(olds, news, exists="Y"):
    return {
        "OldAndNewService": {
            "신구법존재여부": exists,
            "구조문목록": {"조문": olds},
            "신조문목록": {"조문": news},
        }
    }


def test_markers_decide_insert_and_delete():
    parsed = parse_old_and_new_detail(
        _service(
            ["<신 설>", "제9조(폐지되는 조) 내용"],
            ["제8조의2(신설 조) 내용", "<삭 제>"],
        )
    )
    by_label = {a.label: a for a in parsed.articles}
    assert by_label["제8조의2"].change_type is ChangeType.insert
    assert by_label["제8조의2"].before is None
    assert by_label["제9조"].change_type is ChangeType.delete
    assert by_label["제9조"].after is None


def test_unchanged_rows_are_skipped_and_tags_stripped():
    parsed = parse_old_and_new_detail(
        _service(
            ["제1조(목적) 같음", '제2조(정의) <span class="del">갑</span>'],
            ["제1조(목적) 같음", '제2조(정의) <span class="ins">을</span>'],
        )
    )
    assert [(a.label, a.title, a.before, a.after) for a in parsed.articles] == [
        ("제2조", "정의", "제2조(정의) 갑", "제2조(정의) 을")
    ]


def _rows(*texts):
    return [{"content": t, "no": str(i + 1)} for i, t in enumerate(texts)]


def test_real_shape_rows_inherit_article_and_paragraph():
    """실응답: 행은 항·호 단위이고 머리 없는 행은 위의 조·항을 이어받는다."""
    parsed = parse_old_and_new_detail(
        _service(
            _rows(
                "제22조(과징금) ① (생  략)",
                "② 금융위원회는 <P>갑</P>으로 한다.",
                "1. <P>가</P>",
                "2. 그대로",
            ),
            _rows(
                "제22조(과징금) ① (현행과 같음)",
                "② 금융위원회는 <P>을</P>으로 한다.",
                "1. <P>나</P>",
                "2. 그대로",
            ),
        )
    )
    assert [(a.label, a.title) for a in parsed.articles] == [
        ("제22조제2항", "과징금"),
        ("제22조제2항제1호", "과징금"),
    ], "(생 략)↔(현행과 같음) 행과 같은 행은 빠진다"
    assert parsed.articles[0].before == "② 금융위원회는 갑으로 한다."


def test_real_shape_insert_marker_is_wrapped_in_p():
    parsed = parse_old_and_new_detail(
        _service(_rows("<P><신  설></P>"), _rows("<P>제5조의2(특례) 내용</P>"))
    )
    assert [(a.label, a.change_type) for a in parsed.articles] == [
        ("제5조의2", ChangeType.insert)
    ]


def test_duplicate_labels_get_suffix():
    parsed = parse_old_and_new_detail(
        _service(_rows("제5조 가", "나"), _rows("제5조 다", "라"))
    )
    assert [a.label for a in parsed.articles] == ["제5조", "제5조 (2)"]


def test_not_exists_means_fallback():
    assert parse_old_and_new_detail(_service([], [], exists="N")).exists is False
    assert parse_old_and_new_detail(_service([], [])).exists is False  # 행이 없어도 폴백
    # 실응답: 존재여부 N 이면 조문목록 자체가 없고, 잘못된 키로 부르면 'Law' 메시지만 온다
    assert parse_old_and_new_detail({"OldAndNewService": {"신구법존재여부": "N"}}).exists is False
    assert parse_old_and_new_detail({"Law": "일치하는 신구법 없습니다."}).exists is False


def test_search_entries_need_seq():
    payload = {
        "OldAndNewLawSearch": {
            "oldAndNew": [
                {"신구법일련번호": "1", "신구법ID": "001766", "공포번호": "20702",
                 "공포일자": "20260114", "시행일자": "20260921"},
                {"신구법일련번호": "", "신구법ID": "x"},
            ]
        }
    }
    entries = parse_old_and_new_search(payload)
    assert [(e.seq, e.law_id, e.promulgation_no) for e in entries] == [("1", "001766", "20702")]
    assert entries[0].effective_date.isoformat() == "2026-09-21"


def test_extra_fields_drops_mapped_empty_and_secret():
    item = {"법령ID": "1", "새필드": "값", "빈값": "", "법령상세링크": "/DRF?OC=secret"}
    assert extra_fields(item, ["법령ID"], drop=["법령상세링크"]) == {"새필드": "값"}
    assert extra_fields({"법령ID": "1"}, ["법령ID"]) is None
