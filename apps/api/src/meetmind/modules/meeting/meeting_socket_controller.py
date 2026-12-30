"""WebSocket gateway: one socket per browser tab per meeting.

Server -> client: everything published on the meeting topic (filtered per connection) plus `hello`.
Client -> server: set_lang, presenter.claim|release|grant|move, hand.raise|lower|lower_all.
"""
from __future__ import annotations

import asyncio
import logging
import uuid

import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder

from meetmind.api.container import Container
from meetmind.api.guest_access import is_meeting_open
from meetmind.api.security import decode_access
from meetmind.common.errors import DomainError, PermissionDenied
from meetmind.modules.meeting.meeting_model import Connection
from meetmind.modules.meeting.access_service import Actor
from meetmind.modules.meeting.meeting_service import validate_lang
from meetmind.common.topics import meeting_topic

log = logging.getLogger(__name__)
router = APIRouter()

_PROTOCOL = "meetmind"
_KEEP_PRESENT_S = 20  # a connection that is not confirmed for 60 seconds counts as gone


async def _publish_presence(c: Container, meeting_id: str) -> None:
    await c.bus.publish(meeting_topic(meeting_id), {"type": "presence", "online": await c.presence.online(meeting_id)})


async def _keep_present(c: Container, conn: Connection) -> None:
    while True:
        await asyncio.sleep(_KEEP_PRESENT_S)
        try:
            await c.presence.save(conn)
        except Exception:
            log.warning("could not confirm the presence of a connection, trying again")


async def _pump(ws: WebSocket, c: Container, sub, conn: Connection) -> None:
    """Forward bus events to this socket, dropping the ones meant for other readers."""
    while True:
        event = await sub.get()
        try:
            kind = event.get("type")
            if kind == "segment.translation" and event.get("lang") != conn.lang:
                continue
            if kind == "presenter.request":
                actor = await c.access.member(conn.meeting_id, conn.user_id)
                presenter = await c.presenter.state(conn.meeting_id)
                if not (actor.can_manage or (presenter and presenter["user_id"] == conn.user_id)):
                    continue
            await ws.send_json(jsonable_encoder(event))  # events may carry datetimes
        except (WebSocketDisconnect, RuntimeError):
            return  # the socket is gone
        except Exception:
            log.exception("could not deliver %s to a client", event.get("type"))  # keep serving the rest


async def _handle(c: Container, conn: Connection, actor: Actor, msg: dict) -> None:
    meeting_id = conn.meeting_id
    kind = msg.get("type")
    if kind == "set_lang":
        lang = validate_lang(msg.get("lang"))
        conn.lang = lang
        await c.presence.save(conn)
        await c.meeting_repository.update_participant(meeting_id, actor.user_id, display_lang=lang)
        if lang:
            c.spawn(c.translation.backfill(meeting_id, lang))
    elif kind == "presenter.claim":
        await c.presenter.claim(meeting_id, actor)
    elif kind == "presenter.release":
        await c.presenter.release(meeting_id, actor)
    elif kind == "presenter.grant":
        await c.presenter.grant(meeting_id, actor, str(msg.get("user_id", "")))
    elif kind == "presenter.move":
        await c.presenter.move(meeting_id, actor, msg.get("position") or {})
    elif kind == "hand.raise":
        await c.hands.raise_hand(meeting_id, actor)
    elif kind == "hand.lower":
        await c.hands.lower(meeting_id, actor, str(msg.get("user_id") or actor.user_id))
    elif kind == "hand.lower_all":
        await c.hands.lower_all(meeting_id, actor)


def _get_token(ws: WebSocket) -> str:
    """The browser offers two subprotocols, "meetmind" and its token: a socket cannot carry an Authorization header,
    and a token in the address would end up in the logs of every server on the way."""
    offered = ws.scope.get("subprotocols") or []
    if len(offered) != 2 or offered[0] != _PROTOCOL:
        return ""
    return offered[1]


@router.websocket("/ws/meetings/{meeting_id}")
async def meeting_socket(ws: WebSocket, meeting_id: str) -> None:
    c: Container = ws.app.state.container
    try:
        user_id, guest_of = decode_access(_get_token(ws), c.settings.jwt_secret)
        if guest_of is not None and (guest_of != meeting_id or not await is_meeting_open(c, meeting_id)):
            raise PermissionDenied("Khách không vào được phiên này")
        actor = await c.access.member(meeting_id, user_id)
    except (jwt.PyJWTError, DomainError):
        await ws.close(code=4401)
        return
    await ws.accept(subprotocol=_PROTOCOL)

    mine = await c.meeting_repository.get_participant(meeting_id, user_id)
    conn = Connection(uuid.uuid4().hex, meeting_id, user_id, actor.name, mine.display_lang if mine else None)
    await c.presence.save(conn)
    sub = c.bus.subscribe(meeting_topic(meeting_id))
    tasks = [asyncio.create_task(_keep_present(c, conn))]
    try:
        meeting = await c.access.meeting(meeting_id)
        await ws.send_json(
            {
                "type": "hello",
                "status": meeting.status,
                "presenter": await c.presenter.state(meeting_id),
                "online": await c.presence.online(meeting_id),
                "hands": await c.hands.queue(meeting_id),
            }
        )
        tasks.append(asyncio.create_task(_pump(ws, c, sub, conn)))  # after hello, which has to come first
        await _publish_presence(c, meeting_id)
        await c.hands.announce(meeting_id)  # a returning hand takes its place again
        if mine and mine.display_lang:
            c.spawn(c.translation.backfill(meeting_id, mine.display_lang))
        while True:
            msg = await ws.receive_json()
            try:
                actor = await c.access.member(meeting_id, user_id)  # role may have changed meanwhile
                await _handle(c, conn, actor, msg)
            except DomainError as exc:
                await ws.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("socket error")
    finally:
        for task in tasks:
            task.cancel()
        sub.close()
        await c.presence.leave(conn)
        if not await c.presence.has_user(meeting_id, user_id):
            await c.presenter.on_disconnect(meeting_id, user_id)
        await _publish_presence(c, meeting_id)
        await c.hands.announce(meeting_id)
