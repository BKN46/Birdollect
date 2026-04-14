"""WebSocket connection manager for real-time push notifications."""

from typing import Any
import json

from fastapi import WebSocket


class ConnectionManager:
    """Manages active WebSocket connections per player."""

    def __init__(self) -> None:
        self._connections: dict[int, WebSocket] = {}

    async def connect(self, player_id: int, websocket: WebSocket) -> None:
        """Accept and register a WebSocket connection."""
        await websocket.accept()
        # Close existing connection if any
        if player_id in self._connections:
            try:
                await self._connections[player_id].close()
            except Exception:
                pass
        self._connections[player_id] = websocket

    def disconnect(self, player_id: int, websocket: WebSocket | None = None) -> None:
        """Remove a player's WebSocket connection.

        If *websocket* is given, only remove if it is still the stored one.
        This prevents a stale handler from removing a newer connection.
        """
        if websocket is not None:
            if self._connections.get(player_id) is websocket:
                self._connections.pop(player_id, None)
        else:
            self._connections.pop(player_id, None)

    async def send_to_player(self, player_id: int, message: dict[str, Any]) -> bool:
        """Send a JSON message to a specific player. Returns True if sent."""
        ws = self._connections.get(player_id)
        if ws is None:
            return False
        try:
            await ws.send_text(json.dumps(message, ensure_ascii=False))
            return True
        except Exception:
            self.disconnect(player_id)
            return False

    async def broadcast(self, message: dict[str, Any]) -> None:
        """Broadcast a message to all connected players."""
        disconnected: list[int] = []
        for player_id, ws in self._connections.items():
            try:
                await ws.send_text(json.dumps(message, ensure_ascii=False))
            except Exception:
                disconnected.append(player_id)
        for pid in disconnected:
            self.disconnect(pid)

    def is_online(self, player_id: int) -> bool:
        """Check if a player has an active connection."""
        return player_id in self._connections

    @property
    def online_count(self) -> int:
        """Number of currently connected players."""
        return len(self._connections)


# Singleton manager
ws_manager = ConnectionManager()
