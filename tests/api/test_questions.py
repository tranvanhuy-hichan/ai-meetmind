import pytest

from meetmind.modules.question.services.question import NOT_FOUND, _read_answer
from meetmind.modules.live.models.transcript import Segment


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
