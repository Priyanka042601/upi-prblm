"""WebSocket connection manager for live dashboard updates and fraud alerts."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List

from fastapi import WebSocket


class WebSocketHub:
    """Thread-safe / async-safe manager for active WebSocket clients."""

    def __init__(self):
        self._connections: List[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.append(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            if websocket in self._connections:
                self._connections.remove(websocket)

    async def broadcast(self, event_type: str, payload: Dict[str, Any]) -> None:
        message = {"event": event_type, "data": payload}
        async with self._lock:
            targets = list(self._connections)
        stale: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    if ws in self._connections:
                        self._connections.remove(ws)


ws_hub = WebSocketHub()
