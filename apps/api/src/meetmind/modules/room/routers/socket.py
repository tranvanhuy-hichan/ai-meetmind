from __future__ import annotations

import asyncio
import logging
import uuid

import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder

from meetmind.app.container import Container
from meetmind.app.guest_access import is_meeting_open
from meetmind.app.security import decode_access
from meetmind.common.errors import DomainError, PermissionDenied
from meetmind.common.topics import meeting_topic
from meetmind.modules.meeting.services.access import Actor
from meetmind.modules.meeting.services.meeting import validate_lang
from meetmind.modules.room.models.room import Connection

log = logging.getLogger(__name__)
router = APIRouter()

_PROTOCOL = "meetmind"
_KEEP_PRESENT_S = 20    # a connection that is not confirmed for 60 seconds counts as gone


@router.websocket("/ws/meetings/{meeting_id}")
async def meeting_socket(ws: WebSocket, meeting_id: str) -> None:
    c: Container = ws.app.state.container
    try:
        user_id, actor = await _authenticate(c, ws, meeting_id)
    except (jwt.PyJWTError, DomainError):
        await ws.close(code=4401)
        return
    await ws.accept(subprotocol=_PROTOCOL)

    participant = await c.meeting_repository.get_participant(meeting_id, user_id)
    display_lang = None
    if participant:
        display_lang = participant.display_lang
    connection = Connection(uuid.uuid4().hex, meeting_id, user_id, actor.name, display_lang)

    await c.presence.save(connection)
    subscription = c.bus.subscribe(meeting_topic(meeting_id))
    tasks = [asyncio.create_task(_keep_present(c, connection))]
    try:
        await _send_hello(c, ws, meeting_id)
        # started after hello, which has to come first
        tasks.append(asyncio.create_task(_pump(ws, c, subscription, connection)))
        await _publish_presence(c, meeting_id)
        await c.hands.announce(meeting_id)    # a returning hand takes its place again
        if display_lang:
            c.spawn(c.translation.backfill(meeting_id, display_lang))
        await _receive_messages(c, ws, connection)
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("socket error")
    finally:
        await _disconnect(c, tasks, subscription, connection)


async def _authenticate(c: Container, websocket: WebSocket, meeting_id: str) -> tuple[str, Actor]:
    token = _get_token(websocket)
    user_id, guest_of = decode_access(token, c.settings.jwt_secret)

    if guest_of is not None:
        if guest_of != meeting_id or not await is_meeting_open(c, meeting_id):
            raise PermissionDenied("Khách không vào được phiên này")

    actor = await c.access.require_member(meeting_id, user_id)
    return user_id, actor


def _get_token(websocket: WebSocket) -> str:
    offered = websocket.scope.get("subprotocols") or []
    if len(offered) != 2 or offered[0] != _PROTOCOL:
        return ""
    return offered[1]


async def _keep_present(c: Container, connection: Connection) -> None:
    while True:
        await asyncio.sleep(_KEEP_PRESENT_S)
        try:
            await c.presence.save(connection)
        except Exception:
            log.warning("could not confirm the presence of a connection, trying again")


async def _send_hello(c: Container, websocket: WebSocket, meeting_id: str) -> None:
    meeting = await c.access.get_meeting(meeting_id)
    presenter = await c.presenter.state(meeting_id)
    online = await c.presence.online(meeting_id)
    hands = await c.hands.queue(meeting_id)

    hello = {"type": "hello", "status": meeting.status, "presenter": presenter, "online": online, "hands": hands}
    await websocket.send_json(hello)


async def _pump(websocket: WebSocket, c: Container, subscription, connection: Connection) -> None:
    while True:
        event = await subscription.get()
        try:
            if not await _is_for_client(c, event, connection):
                continue
            payload = jsonable_encoder(event)    # events may carry datetimes
            await websocket.send_json(payload)
        except (WebSocketDisconnect, RuntimeError):
            return    # the socket is gone
        except Exception:
            log.exception("could not deliver %s to a client", event.get("type"))    # keep serving the rest


async def _is_for_client(c: Container, event: dict, connection: Connection) -> bool:
    kind = event.get("type")
    if kind == "segment.translation" and event.get("lang") != connection.lang:
        return False
    if kind != "presenter.request":
        return True

    actor = await c.access.require_member(connection.meeting_id, connection.user_id)
    presenter = await c.presenter.state(connection.meeting_id)
    if actor.can_manage:
        return True
    if not presenter:
        return False
    return presenter["user_id"] == connection.user_id


async def _publish_presence(c: Container, meeting_id: str) -> None:
    online = await c.presence.online(meeting_id)
    topic = meeting_topic(meeting_id)
    await c.bus.publish(topic, {"type": "presence", "online": online})


async def _receive_messages(c: Container, websocket: WebSocket, connection: Connection) -> None:
    while True:
        message = await websocket.receive_json()
        try:
            # role may have changed meanwhile
            actor = await c.access.require_member(connection.meeting_id, connection.user_id)
            await _handle(c, connection, actor, message)
        except DomainError as error:
            await websocket.send_json({"type": "error", "message": str(error)})


async def _handle(c: Container, connection: Connection, actor: Actor, message: dict) -> None:
    meeting_id = connection.meeting_id
    kind = message.get("type")
    if kind == "set_lang":
        await _set_language(c, connection, actor, message.get("lang"))
    elif kind == "presenter.claim":
        await c.presenter.claim(meeting_id, actor)
    elif kind == "presenter.release":
        await c.presenter.release(meeting_id, actor)
    elif kind == "presenter.grant":
        target_id = str(message.get("user_id", ""))
        await c.presenter.grant(meeting_id, actor, target_id)
    elif kind == "presenter.move":
        position = message.get("position") or {}
        await c.presenter.move(meeting_id, actor, position)
    elif kind == "hand.raise":
        await c.hands.raise_hand(meeting_id, actor)
    elif kind == "hand.lower":
        target_id = str(message.get("user_id") or actor.user_id)
        await c.hands.lower(meeting_id, actor, target_id)
    elif kind == "hand.lower_all":
        await c.hands.lower_all(meeting_id, actor)


async def _set_language(c: Container, connection: Connection, actor: Actor, requested_lang) -> None:
    lang = validate_lang(requested_lang)
    connection.lang = lang
    await c.presence.save(connection)
    await c.meeting_repository.set_participant_language(connection.meeting_id, actor.user_id, lang)
    if lang:
        c.spawn(c.translation.backfill(connection.meeting_id, lang))


async def _disconnect(c: Container, tasks: list[asyncio.Task], subscription, connection: Connection) -> None:
    meeting_id = connection.meeting_id
    for task in tasks:
        task.cancel()
    subscription.close()
    await c.presence.leave(connection)

    # the same user may still be connected from another tab or device
    has_other_connection = await c.presence.has_user(meeting_id, connection.user_id)
    if not has_other_connection:
        await c.presenter.on_disconnect(meeting_id, connection.user_id)

    await _publish_presence(c, meeting_id)
    await c.hands.announce(meeting_id)
