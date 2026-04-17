"""WebSocket connection manager for real-time push notifications."""

from typing import Any
import json

from fastapi import WebSocket

SESSION_REPLACED_CLOSE_CODE = 4001
SESSION_REPLACED_CLOSE_REASON = "session_replaced"
SESSION_ACTIVE_CLOSE_CODE = 4002
SESSION_ACTIVE_CLOSE_REASON = "session_active_elsewhere"


class ConnectionManager:
    """Manages active WebSocket connections per player."""

    def __init__(self) -> None:
        self._connections: dict[int, WebSocket] = {}

    async def connect(
        self,
        player_id: int,
        websocket: WebSocket,
        takeover: bool = False,
    ) -> bool:
        """Accept and register a WebSocket connection.

        Returns True when the websocket becomes the active session. When an
        active session already exists and *takeover* is False, the newcomer is
        accepted only long enough to receive a close frame and then rejected.
        """
        existing = self._connections.get(player_id)

        if existing is not None and existing is not websocket:
            await websocket.accept()

            if not takeover:
                await websocket.close(
                    code=SESSION_ACTIVE_CLOSE_CODE,
                    reason=SESSION_ACTIVE_CLOSE_REASON,
                )
                return False

            self._connections[player_id] = websocket
            try:
                await existing.close(
                    code=SESSION_REPLACED_CLOSE_CODE,
                    reason=SESSION_REPLACED_CLOSE_REASON,
                )
            except Exception:
                pass
            return True

        await websocket.accept()
        self._connections[player_id] = websocket
        return True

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
