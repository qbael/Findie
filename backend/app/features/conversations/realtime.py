"""Single-process fanout; PostgreSQL history is authoritative on reconnect."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder

from backend.app.shared.dependencies import COOKIE_NAME, find_session, token_hash


@dataclass(eq=False)
class Connection:
    socket: WebSocket
    user_id: str
    session_hash: str
    events: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=256))


class Realtime:
    # shortcut: registry is process-local; add PostgreSQL fanout before enabling multiple workers.
    def __init__(self):
        self.connections = set()

    def register(self, socket, user_id, session_hash):
        connection = Connection(socket, str(user_id), session_hash)
        connection.events.put_nowait({"type": "ready"})
        self.connections.add(connection)
        return connection

    async def publish(self, user_ids, event):
        targets = {str(value) for value in user_ids}
        event = jsonable_encoder(event)
        for connection in tuple(self.connections):
            if connection.user_id in targets:
                try:
                    connection.events.put_nowait(event)
                except asyncio.QueueFull:
                    self.connections.discard(connection)
                    with suppress(Exception):
                        await connection.socket.close(code=1013)

    async def close_session(self, session_hash):
        await self._close(lambda c: c.session_hash == session_hash)

    async def close_user(self, user_id):
        await self._close(lambda c: c.user_id == str(user_id))

    async def close(self):
        await self._close(lambda c: True)

    async def _close(self, predicate):
        for connection in tuple(self.connections):
            if predicate(connection):
                self.connections.discard(connection)
                with suppress(Exception):
                    await connection.socket.close(code=1008)


router = APIRouter()


@router.websocket("/api/ws")
async def websocket(socket: WebSocket):
    app = socket.app
    if socket.headers.get("origin") not in app.state.settings.cors_origins:
        await socket.close(code=1008)
        return
    token = socket.cookies.get(COOKIE_NAME)
    async with app.state.session_factory() as session:
        auth = await find_session(session, token)
        if auth is None:
            await socket.close(code=1008)
            return
        user_id = auth[1].id
    await socket.accept()
    connection = app.state.realtime.register(socket, user_id, token_hash(token))

    async def send_events():
        while True:
            await socket.send_json(await connection.events.get())

    async def check_session():
        while True:
            await asyncio.sleep(25)
            async with app.state.session_factory() as session:
                if await find_session(session, token) is None:
                    await socket.close(code=1008)
                    return
            try:
                connection.events.put_nowait({"type": "ping"})
            except asyncio.QueueFull:
                await socket.close(code=1013)
                return

    async def receive_heartbeat():
        while True:
            data = await socket.receive_text()
            if len(data) > 128 or data not in (
                "pong",
                '{"type":"pong"}',
                '{"type": "pong"}',
            ):
                await socket.close(code=1008)
                return

    tasks = [
        asyncio.create_task(send_events()),
        asyncio.create_task(receive_heartbeat()),
        asyncio.create_task(check_session()),
    ]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        app.state.realtime.connections.discard(connection)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
