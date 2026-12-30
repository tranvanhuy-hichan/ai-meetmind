from __future__ import annotations

from meetmind.integrations.bot.demo_script import SCRIPT
from meetmind.modules.live.models.transcript import Segment, Translation


def _build_table() -> dict[tuple[str, str], str]:
    table = {}
    for line in SCRIPT:
        for lang, translated_text in line["tr"].items():
            table[(line["text"], lang)] = translated_text
    return table


_TABLE = _build_table()


class DemoTranslator:
    async def translate(
        self,
        segments: list[Segment],
        target_lang: str,
        context: list[Segment] | None = None,
        glossary: dict[str, str] | None = None,
    ) -> list[Translation]:
        translations = []
        for segment in segments:
            untranslated = f"[{target_lang}] {segment.text}"
            text = _TABLE.get((segment.text, target_lang), untranslated)
            translation = Translation(segment_id=segment.id, target_lang=target_lang, text=text, model="demo")
            translations.append(translation)
        return translations
