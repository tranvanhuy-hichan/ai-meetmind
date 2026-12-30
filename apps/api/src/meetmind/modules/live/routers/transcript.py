from __future__ import annotations

from fastapi import APIRouter, Query

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.live.schemas.transcript import segment_view
from meetmind.modules.meeting.services.meeting import validate_lang

router = APIRouter(prefix="/api/meetings/{meeting_id}/transcript", tags=["transcript"])


@router.get("")
async def get_transcript(meeting_id: str, user: CurrentUser, c: AppContainer, lang: str | None = Query(None)) -> dict:
    await c.access.require_member(meeting_id, user.id)
    lang = validate_lang(lang)
    segments = await c.transcript_repository.list_segments(meeting_id)

    translations = {}
    if lang:
        translations = await c.transcript_repository.list_translations(meeting_id, lang)

    segment_views = []
    for segment in segments:
        view = segment_view(segment)
        view["translation"] = None
        if segment.id in translations:
            view["translation"] = translations[segment.id].text
        segment_views.append(view)

    return {"lang": lang, "segments": segment_views}


@router.post("/translate", status_code=202)
async def translate_transcript(meeting_id: str, user: CurrentUser, c: AppContainer, lang: str = Query(...)) -> dict:
    await c.access.require_member(meeting_id, user.id)
    target = validate_lang(lang)
    if target:
        c.spawn(c.translation.backfill(meeting_id, target, limit=1000))
    return {"ok": True}
