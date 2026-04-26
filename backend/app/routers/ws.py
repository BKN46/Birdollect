"""WebSocket endpoint for real-time game updates and action requests.

Handles both server pushes (tick results, events) and client-initiated
game actions (travel, shoot, return home, etc.) via a request/response protocol.

Client sends:
  {"action": "travel", "data": {"location_id": "ne_city_park"}, "req_id": "uuid"}
  "ping"

Server sends:
  {"type": "action_result", "action": "travel", "req_id": "uuid", "data": {...}, "player": {...}}
  {"type": "action_error", "action": "travel", "req_id": "uuid", "error": "..."}
  {"type": "tick_result", "data": {...}}   (server push)
  {"type": "pong"}
"""

import json
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.database import async_session_factory
from app.services.game_actions import (
    GameActionError,
    build_player_runtime_dict,
    do_admin_add_card,
    do_admin_adjust_money,
    do_admin_regenerate_card_art,
    do_admin_regenerate_equipment_art,
    do_admin_remove_card,
    do_get_dex,
    do_get_admin_data,
    do_get_inventory,
    do_get_rankings,
    do_get_regions,
    do_get_home_data,
    do_get_shop,
    do_get_status,
    do_purchase_item,
    do_set_battery_loadout,
    do_report_bird_art_issue,
    do_return_home,
    do_sell_item,
    do_sell_cards,
    do_shoot_nearby,
    do_sync,
    do_toggle_card_lock,
    do_travel,
)
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["websocket"])
logger = logging.getLogger(__name__)

# Actions that modify player state → include player dict in response
_STATE_CHANGING_ACTIONS = {
    "travel",
    "shoot_nearby",
    "return_home",
    "sell_cards",
    "sell_item",
    "purchase_item",
    "set_battery_loadout",
    "sync",
    "get_home_data",
    "admin_adjust_money",
    "admin_add_card",
    "admin_remove_card",
}


async def _dispatch_action(
    player_id: int, action: str, data: dict[str, Any]
) -> tuple[Any, dict[str, Any] | None]:
    """Execute a game action and return (result_data, player_dict | None).

    Raises GameActionError on validation failures.
    """
    # All other actions need a DB session
    async with async_session_factory() as session:
        result: Any
        player_dict: dict[str, Any] | None = None

        if action == "travel":
            result = await do_travel(
                session,
                player_id,
                str(data.get("location_id", "")),
                str(data.get("travel_mode", "standard")),
            )
        elif action == "shoot_nearby":
            result = await do_shoot_nearby(session, player_id)
        elif action == "return_home":
            result = await do_return_home(session, player_id)
        elif action == "get_status":
            result = await do_get_status(session, player_id)
        elif action == "get_home_data":
            result = await do_get_home_data(session, player_id)
        elif action == "get_dex":
            result = await do_get_dex(session, player_id)
        elif action == "get_inventory":
            result = await do_get_inventory(session, player_id)
        elif action == "get_shop":
            result = await do_get_shop(session, player_id)
        elif action == "get_admin_data":
            result = await do_get_admin_data(session, player_id)
        elif action == "get_rankings":
            result = await do_get_rankings(session, player_id)
        elif action == "get_regions":
            result = await do_get_regions(session, player_id)
        elif action == "sell_cards":
            result = await do_sell_cards(
                session,
                player_id,
                data.get("card_stack_ids", []),
                data.get("quantities", []),
            )
        elif action == "toggle_card_lock":
            result = await do_toggle_card_lock(
                session,
                player_id,
                int(data.get("stack_id", 0)),
                bool(data.get("is_locked", False)),
            )
        elif action == "purchase_item":
            result = await do_purchase_item(
                session,
                player_id,
                data.get("item_id", ""),
            )
        elif action == "set_battery_loadout":
            result = await do_set_battery_loadout(
                session,
                player_id,
                int(data.get("battery_loadout", 0)),
            )
        elif action == "sell_item":
            result = await do_sell_item(
                session,
                player_id,
                str(data.get("item_id", "")),
            )
        elif action == "report_bird_art_issue":
            result = await do_report_bird_art_issue(
                session,
                player_id,
                str(data.get("bird_id", "")),
                str(data.get("behavior_id", "")),
                int(data.get("template_number", 0)),
                str(data.get("issue_type", "")),
                str(data.get("description", "")),
            )
        elif action == "admin_adjust_money":
            result = await do_admin_adjust_money(
                session,
                player_id,
                int(data.get("delta", 0)),
            )
        elif action == "admin_add_card":
            result = await do_admin_add_card(
                session,
                player_id,
                str(data.get("bird_id", "")),
                str(data.get("behavior_id", "")),
                int(data.get("template_number", 0)),
                str(data.get("card_rarity", "")),
                int(data.get("quantity", 1)),
                data.get("obtained_at"),
            )
        elif action == "admin_remove_card":
            result = await do_admin_remove_card(
                session,
                player_id,
                int(data.get("stack_id", 0)),
                int(data.get("quantity", 1)),
            )
        elif action == "admin_regenerate_card_art":
            result = await do_admin_regenerate_card_art(
                session,
                player_id,
                str(data.get("bird_id", "")),
                str(data.get("behavior_id", "")),
                int(data.get("template_number", 0)),
                data.get("prompt"),
            )
        elif action == "admin_regenerate_equipment_art":
            result = await do_admin_regenerate_equipment_art(
                session,
                player_id,
                str(data.get("equipment_id", "")),
                data.get("prompt"),
            )
        elif action == "sync":
            result = await do_sync(session, player_id)
        else:
            raise GameActionError(f"Unknown action: {action}")

        # For state-changing actions, include fresh player state
        if action in _STATE_CHANGING_ACTIONS:
            from app.models.player import Player
            from sqlalchemy import select

            res = await session.execute(
                select(Player).where(Player.id == player_id)
            )
            player = res.scalar_one_or_none()
            if player is not None:
                player_dict = await build_player_runtime_dict(session, player)

        await session.commit()
        return result, player_dict


@router.websocket("/ws/{player_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    player_id: int,
    takeover: bool = False,
) -> None:
    """WebSocket connection for real-time updates and game actions.

    Server push message types:
    - tick_result: Per-minute shooting settlement
    - travel_arrived: Player arrived at destination
    - returned_home: Player returned home
    - art_ready: Card art image is now available

    Client action types:
        - travel, shoot_nearby, return_home, get_status, get_home_data, get_regions,
            get_dex, get_rankings, sell_cards, toggle_card_lock, get_inventory, get_shop, purchase_item, set_battery_loadout, sell_item,
            report_bird_art_issue,
            get_admin_data, admin_adjust_money, admin_add_card, admin_remove_card,
            admin_regenerate_card_art, admin_regenerate_equipment_art, sync
    """
    accepted = await ws_manager.connect(player_id, websocket, takeover=takeover)
    if not accepted:
        logger.debug("WS rejected duplicate session: player %d", player_id)
        return

    logger.info("WS connected: player %d", player_id)

    async def _send(msg: dict[str, Any]) -> None:
        """Send a response directly on THIS handler's websocket."""
        await websocket.send_text(json.dumps(msg, ensure_ascii=False))

    try:
        while True:
            raw = await websocket.receive_text()

            # Heartbeat
            if raw == "ping":
                await _send({"type": "pong"})
                continue

            # Parse action request
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await _send({
                    "type": "action_error",
                    "action": None,
                    "req_id": None,
                    "error": "Invalid JSON",
                })
                continue

            action = msg.get("action")
            req_id = msg.get("req_id")
            data = msg.get("data", {})

            if not action:
                await _send({
                    "type": "action_error",
                    "action": None,
                    "req_id": req_id,
                    "error": "Missing 'action' field",
                })
                continue

            # Dispatch action
            try:
                result, player_dict = await _dispatch_action(player_id, action, data)
                response: dict[str, Any] = {
                    "type": "action_result",
                    "action": action,
                    "req_id": req_id,
                    "data": result,
                }
                if player_dict is not None:
                    response["player"] = player_dict
                await _send(response)

            except GameActionError as e:
                await _send({
                    "type": "action_error",
                    "action": action,
                    "req_id": req_id,
                    "error": e.message,
                })

            except Exception:
                logger.exception("WS action exception: player=%d action=%s", player_id, action)
                await _send({
                    "type": "action_error",
                    "action": action,
                    "req_id": req_id,
                    "error": "Internal server error",
                })

    except WebSocketDisconnect as exc:
        ws_manager.disconnect(player_id, websocket)
        logger.info("WS disconnected: player %d code=%d", player_id, exc.code)

