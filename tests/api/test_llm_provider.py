from __future__ import annotations

import pytest

from meetmind.app.adapters import chat_settings

LOCAL = {"base_url": "http://ollama", "report_model": "qwen", "embed_model": "bge-m3"}
GEMINI = {"base_url": "http://gemini", "api_key": "k", "report_model": "flash"}


def test_local_is_the_default():
    assert chat_settings({**LOCAL, "gemini": GEMINI})["base_url"] == "http://ollama"


def test_gemini_replaces_the_chat_model_only_when_chosen():
    config = {**LOCAL, "provider": "gemini", "gemini": GEMINI}
    assert chat_settings(config)["report_model"] == "flash"
    assert config["base_url"] == "http://ollama"    # embeddings still read the local address


def test_gemini_without_a_key_stops_at_start():
    with pytest.raises(ValueError):
        chat_settings({**LOCAL, "provider": "gemini", "gemini": {"api_key": ""}})
