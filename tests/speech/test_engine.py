from __future__ import annotations

from types import SimpleNamespace

from meetmind_speech.engine import FasterWhisperEngine, choose_language, is_made_up


def test_only_the_languages_of_the_meeting_are_chosen():
    assert choose_language(["vi", "en"], {"fi": 0.8, "vi": 0.1, "en": 0.01}) == "vi"


def test_another_language_has_to_be_clearly_more_likely():
    assert choose_language(["vi", "en"], {"vi": 0.4, "en": 0.6}) == "vi"
    assert choose_language(["vi", "en"], {"vi": 0.05, "en": 0.9}) == "en"


def test_expected_language_when_nothing_was_recognised():
    assert choose_language(["vi", "en"], {}) == "vi"


def test_repeated_or_uncertain_text_is_made_up():
    assert is_made_up(SimpleNamespace(text="xin chào", compression_ratio=20.0, avg_logprob=-0.1))
    assert is_made_up(SimpleNamespace(text="xin chào", compression_ratio=1.2, avg_logprob=-1.6))
    assert not is_made_up(SimpleNamespace(text="xin chào", compression_ratio=1.2, avg_logprob=-0.4))


def test_video_outros_are_made_up_even_when_the_model_is_sure():
    outro = "Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn"
    assert is_made_up(SimpleNamespace(text=outro, compression_ratio=1.2, avg_logprob=-0.1))
    meeting_talk = "Mọi người nhớ đăng ký lịch họp tuần sau"
    assert not is_made_up(SimpleNamespace(text=meeting_talk, compression_ratio=1.2, avg_logprob=-0.1))


def test_a_short_clip_is_not_guessed():
    engine = FasterWhisperEngine(languages=["vi", "en"])    # no model is loaded, so guessing would fail
    assert engine._detect_language([0.0] * 16000)[1] == "vi"
