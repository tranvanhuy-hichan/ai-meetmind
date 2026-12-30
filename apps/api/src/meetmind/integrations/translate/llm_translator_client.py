from __future__ import annotations

from meetmind.common.languages import language_name
from meetmind.modules.live.models.transcript import Segment, Translation
from meetmind.common.ports import LLM


class LLMTranslator:
    def __init__(self, llm: LLM, model_label: str = "llm"):
        self._llm = llm
        self._label = model_label

    async def translate(
        self,
        segments: list[Segment],
        target_lang: str,
        context: list[Segment] | None = None,
        glossary: dict[str, str] | None = None,
    ) -> list[Translation]:
        context_text = _format_context(context)
        glossary_text = _format_glossary(glossary)

        translations: list[Translation] = []
        for segment in segments:
            source_language = "the original language"
            if segment.lang:
                source_language = language_name(segment.lang)
            variables = {
                "source_lang": source_language,
                "target_lang": language_name(target_lang),
                "glossary": glossary_text,
                "context": context_text,
                "text": segment.text,
            }
            text = await self._llm.complete_text("translate", variables)
            translation = Translation(segment_id=segment.id, target_lang=target_lang, text=text, model=self._label)
            translations.append(translation)
        return translations


def _format_context(context: list[Segment] | None) -> str:
    if not context:
        return "(none)"
    lines = [f"{segment.speaker}: {segment.text}" for segment in context]
    return "\n".join(lines)


def _format_glossary(glossary: dict[str, str] | None) -> str:
    if not glossary:
        return "(none)"
    lines = [f"{term} = {meaning}" for term, meaning in glossary.items()]
    return "\n".join(lines)
