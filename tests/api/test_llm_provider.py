from __future__ import annotations

import httpx
import pytest

from meetmind.app.adapters import chat_settings
from meetmind.integrations.llm import openai_llm_client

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


async def test_a_busy_model_is_asked_again(monkeypatch):
    monkeypatch.setattr(openai_llm_client, "RETRY_DELAYS_S", (0, 0))
    statuses = [503, 200]

    def reply(request):
        return httpx.Response(statuses.pop(0), json={"choices": [{"message": {"content": "ok"}}]})

    client = httpx.AsyncClient(base_url="http://model", transport=httpx.MockTransport(reply))
    llm = openai_llm_client.OpenAICompatLLM(None, "http://model", "m", client=client)
    assert await llm._chat([], json_mode=False) == "ok"
    assert statuses == []
