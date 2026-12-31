from types import SimpleNamespace

import pytest

from meetmind.modules.question.services.question import NOT_FOUND, _answer_from_names, _read_answer, _read_minutes
from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.minutes.models.minutes import Decision, Minutes


def segment(number: int, text: str) -> Segment:
    return Segment(id=f"s{number}", meeting_id="m", speaker="Lan", start_ms=number, end_ms=number + 1, text=text)


def test_made_up_sources_are_dropped():
    labelled = {"L1": segment(1, "giá là hai mươi triệu")}
    answer = _read_answer({"answer": "20 triệu", "evidence": ["[L1]", "L9", "L1"]}, labelled)
    assert [s.id for s in answer.sources] == ["s1"]


@pytest.mark.parametrize("raw", [{"answer": "20 triệu", "evidence": ["L9"]}, {"answer": "", "evidence": ["L1"]}, {}])
def test_an_answer_without_a_source_is_no_answer(raw):
    assert _read_answer(raw, {"L1": segment(1, "xin chào")}).text == NOT_FOUND


def test_a_member_asks_and_gets_the_sentence_back(client, make_user, make_org):
    host = make_user("host@example.com", "Chủ trì")
    other = make_user("other@example.com", "Người ngoài")
    meeting = client.post("/api/meetings", json={"org_id": make_org(host), "title": "Họp"}, headers=host.headers).json()["id"]
    repo = client.app.state.container.transcript_repository
    for number, text in enumerate(["xin chào mọi người", "chốt giá hai mươi triệu"]):
        line = Segment(id=f"s{number}", meeting_id=meeting, speaker="Lan", start_ms=number, end_ms=number + 1, text=text)
        client.portal.call(repo.add_segment, line)
    path = f"/api/meetings/{meeting}/questions"

    answer = client.post(path, json={"question": "chốt giá bao nhiêu"}, headers=host.headers).json()
    assert [source["id"] for source in answer["sources"]] == ["s1"]
    assert client.post(path, json={"question": "chốt giá"}, headers=other.headers).status_code == 403
    assert client.post(path, json={"question": "  "}, headers=host.headers).status_code == 400


def test_who_was_there_and_what_someone_said_come_from_the_speaker_names():
    segments = [
        SimpleNamespace(speaker="Trần Văn Huy", text="Xin chào"),
        SimpleNamespace(speaker="Lê Lan", text="Chào anh"),
        SimpleNamespace(speaker="Trần Văn Huy", text="Bắt đầu nhé"),
    ]
    people = _answer_from_names("cuộc họp bao gồm những ai?", segments)
    assert "Trần Văn Huy, Lê Lan" in people.text

    said = _answer_from_names("hhuy đã nói gì", segments)
    assert [segment.text for segment in said.sources] == ["Xin chào", "Bắt đầu nhé"]

    assert _answer_from_names("Huy đã nói gì về ngân sách", segments) is None
    assert _answer_from_names("ai nhận việc gì?", segments) is None


def test_conclusions_and_summary_come_from_the_minutes():
    minutes = Minutes(summary="Đã chào hỏi.", decisions=[Decision("Chốt ngân sách", "s1")])
    segments = [segment(1, "chốt ngân sách nhé")]

    for question in ("kết luận cuộc họp này là gì", "Đã chốt những gì?"):
        answer = _read_minutes(question, minutes, segments)
        assert "Chốt ngân sách" in answer.text
        assert [s.id for s in answer.sources] == ["s1"]

    assert _read_minutes("tóm tắt cuộc họp", minutes, segments).text == "Đã chào hỏi."
    assert "không ghi việc" in _read_minutes("ai nhận việc gì?", minutes, segments).text
    assert _read_minutes("kết luận về ngân sách là gì", minutes, segments) is None
    assert _answer_from_names("có ai tham gia cuộc họp", segments) is not None


def test_an_answer_from_a_document_needs_no_spoken_line():
    reply = {"from": "documents", "evidence": [], "answer": "Ngân sách 15 triệu"}
    assert _read_answer(reply, {}).text == "Ngân sách 15 triệu"
    assert _read_answer({**reply, "from": "transcript"}, {}).text == NOT_FOUND
