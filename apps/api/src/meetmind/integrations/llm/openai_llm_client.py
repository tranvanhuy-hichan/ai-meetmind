from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx

from meetmind.integrations.llm.prompt_library import PromptLibrary

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
_JSON_ATTEMPTS = 2


BUSY_STATUSES = (429, 500, 502, 503)    # a hosted model that is overloaded for a moment
RETRY_DELAYS_S = (1.0, 3.0)


class LLMError(RuntimeError):
    pass


class OpenAICompatLLM:
    def __init__(
        self,
        prompts: PromptLibrary,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_s: float = 120.0,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
        client: httpx.AsyncClient | None = None,
    ):
        self._prompts = prompts
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._reasoning_effort = reasoning_effort
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if client is None:
            client = httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s)
        self._client = client

    async def complete_text(self, prompt_id: str, variables: dict[str, Any]) -> str:
        prompt = self._prompts.render(prompt_id, variables)
        messages = [{"role": "user", "content": prompt}]
        reply = await self._chat(messages, json_mode=False)
        return _THINK.sub("", reply).strip()

    async def complete_json(self, prompt_id: str, variables: dict[str, Any], schema: dict) -> dict:
        prompt = self._prompts.render(prompt_id, variables)
        messages = [{"role": "user", "content": prompt}]
        last_error = ""
        for _ in range(_JSON_ATTEMPTS):
            reply = await self._chat(messages, json_mode=True)
            try:
                data = _extract_json(reply)
                missing = [key for key in schema.get("required", []) if key not in data]
                if not missing:
                    return data
                last_error = f"missing keys: {', '.join(missing)}"
            except ValueError as error:
                last_error = str(error)

            correction = f"Your reply was invalid ({last_error}). Return only the corrected JSON object."
            messages = messages + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": correction},
            ]
        raise LLMError(f"model did not return valid JSON: {last_error}")

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _chat(self, messages: list[dict], json_mode: bool) -> str:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": self._temperature,
            "stream": False,
        }
        if self._max_tokens:
            body["max_tokens"] = self._max_tokens
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        response = await self._post(body)
        if response.status_code == 400 and json_mode:    # some servers reject response_format
            body.pop("response_format")
            response = await self._post(body)
        if response.status_code >= 400:
            raise LLMError(f"LLM server returned {response.status_code}: {response.text[:200]}")

        content = response.json()["choices"][0]["message"]["content"]
        return content or ""

    async def _post(self, body: dict[str, Any]) -> httpx.Response:
        response = await self._client.post("/chat/completions", json=body)
        for delay in RETRY_DELAYS_S:
            if response.status_code not in BUSY_STATUSES:
                break
            await asyncio.sleep(delay)
            response = await self._client.post("/chat/completions", json=body)
        return response


def _extract_json(text: str) -> dict:
    text = _THINK.sub("", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in the model output")
    return json.loads(text[start : end + 1])
