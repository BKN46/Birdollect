"""Async LLM-generated flavor text for high-rarity card stacks."""

from __future__ import annotations

import logging
import re
from typing import Final

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.player import PlayerCardStack
from app.services.game_data import game_data
from app.services.llm_engine import LLMEngineError, LLMMessage, LLMTextPart, query_llm
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)

CARD_STORY_ELIGIBLE_RARITIES: Final[frozenset[str]] = frozenset({"gold", "competition", "collection"})
CARD_STORY_PREPARING_STATUSES: Final[frozenset[str]] = frozenset({"queued", "running"})
CARD_STORY_MAX_LENGTH = 120
CARD_STORY_MIN_LENGTH = 40


def card_rarity_supports_story(card_rarity: str) -> bool:
    """Return whether a card rarity should receive generated flavor text."""
    return card_rarity in CARD_STORY_ELIGIBLE_RARITIES


def ensure_card_story_state(stack: PlayerCardStack) -> None:
    """Normalize a stack's story fields so old rows stay compatible."""
    story_text = stack.capture_story or ""
    story_status = stack.capture_story_status or "not_needed"

    if stack.capture_story != story_text:
        stack.capture_story = story_text
    if stack.capture_story_status != story_status:
        stack.capture_story_status = story_status

    if not card_rarity_supports_story(stack.card_rarity):
        stack.capture_story = ""
        stack.capture_story_status = "not_needed"
        stack.capture_story_error = None
        return

    if story_text.strip():
        stack.capture_story_status = "ready"
        stack.capture_story_error = None
        return

    stack.capture_story = ""

    if stack.capture_story_status in {"queued", "running", "failed"}:
        return

    stack.capture_story_status = "queued"
    stack.capture_story_error = None


def get_public_card_story_status(stack: PlayerCardStack) -> str:
    """Map internal generation state to the frontend-facing status."""
    ensure_card_story_state(stack)
    if stack.capture_story_status in CARD_STORY_PREPARING_STATUSES:
        return "preparing"
    return stack.capture_story_status


def _build_prompt_context(stack: PlayerCardStack) -> str:
    bird = game_data.birds.get(stack.bird_id)
    behavior = game_data.behaviors.get(stack.behavior_id)
    rarity = game_data.card_rarities.get(stack.card_rarity)
    bird_info = game_data.bird_info.get(stack.bird_id)

    parts = [
        f"鸟名：{bird.name_cn if bird else stack.bird_id}",
        f"英文名：{bird.name_en if bird else stack.bird_id}",
        f"学名：{bird.scientific_name if bird else stack.bird_id}",
        f"动作：{behavior.name_cn if behavior else stack.behavior_id}",
        f"卡名：{stack.display_name}",
        f"卡片级稀有度：{rarity.name_cn if rarity else stack.card_rarity}",
        f"模板编号：{stack.template_number}",
    ]

    if bird_info is not None:
        if bird_info.appearance_summary:
            parts.append(f"形态摘要：{bird_info.appearance_summary[:80]}")
        elif bird_info.key_traits:
            parts.append("关键特征：" + "；".join(bird_info.key_traits[:5]))

        behavior_note = bird_info.behavior_notes.get(stack.behavior_id, "")
        if behavior_note:
            parts.append(f"动作补充：{behavior_note[:60]}")

    return "\n".join(parts)


def _strip_wrapping_quotes(text: str) -> str:
    stripped = text.strip()
    while len(stripped) >= 2 and stripped[0] in {'"', "'", "“", "‘", "「", "『"} and stripped[-1] in {'"', "'", "”", "’", "」", "』"}:
        stripped = stripped[1:-1].strip()
    return stripped


def _clean_story_text(text: str) -> str:
    normalized = re.sub(r"[\r\n\t]+", "", text).strip()
    normalized = re.sub(r"\s{2,}", " ", normalized)
    normalized = _strip_wrapping_quotes(normalized)
    if len(normalized) > CARD_STORY_MAX_LENGTH:
        normalized = normalized[:CARD_STORY_MAX_LENGTH].rstrip("，、；：,. ")
        if normalized and normalized[-1] not in "。！？!?.":
            normalized += "。"
    return normalized


def _build_story_messages(stack: PlayerCardStack) -> list[LLMMessage]:
    context = _build_prompt_context(stack)
    return [
        LLMMessage(
            role="system",
            parts=[
                LLMTextPart(
                    "你是观鸟照片卡的文案作者。请只输出一段中文短文，长度约100字，"
                    "聚焦快门按下瞬间鸟的动作、姿态、神情与现场气息。"
                    "文字要准确、克制、具体，接近自然观察笔记，不要使用标题、引号、项目符号、对白、过度修辞或超自然内容。"
                )
            ],
        ),
        LLMMessage(
            role="user",
            parts=[
                LLMTextPart(
                    "请根据以下卡片信息写一段描述。"
                    "必须体现鸟在被拍下时的行为神态。"
                    "只输出最终文案，不要解释。\n"
                    f"{context}"
                )
            ],
        ),
    ]


async def retry_failed_card_story_jobs(session: AsyncSession) -> int:
    """Requeue failed high-rarity story generations for a later retry."""
    result = await session.execute(
        update(PlayerCardStack)
        .where(PlayerCardStack.capture_story_status == "failed")
        .values(capture_story_status="queued", capture_story_error=None)
    )
    return int(result.rowcount or 0)


async def process_card_story_jobs(session: AsyncSession) -> int:
    """Generate one queued card-story description, if any are waiting."""
    result = await session.execute(
        select(PlayerCardStack)
        .where(PlayerCardStack.capture_story_status == "queued")
        .order_by(PlayerCardStack.last_obtained_at.desc(), PlayerCardStack.id.desc())
        .limit(1)
    )
    stack = result.scalar_one_or_none()
    if stack is None:
        return 0

    ensure_card_story_state(stack)
    if stack.capture_story_status != "queued":
        await session.commit()
        return 0

    stack.capture_story_status = "running"
    stack.capture_story_error = None
    await session.commit()

    try:
        response = await query_llm(_build_story_messages(stack))
        story = _clean_story_text(response.text)
        if len(story) < CARD_STORY_MIN_LENGTH:
            raise LLMEngineError(f"Generated story too short: {story!r}")

        stack.capture_story = story
        stack.capture_story_status = "ready"
        stack.capture_story_error = None
        await session.commit()

        await ws_manager.send_to_player(stack.player_id, {
            "type": "card_story_ready",
            "data": {
                "stack_id": stack.id,
                "capture_story": story,
                "capture_story_status": "ready",
            },
        })
        logger.info("Card story ready for stack %s", stack.id)
    except Exception as exc:
        await session.rollback()
        stack.capture_story_status = "failed"
        stack.capture_story_error = str(exc)[:500]
        stack.capture_story = ""
        await session.commit()
        logger.warning("Card story generation failed for stack %s: %s", stack.id, exc)

    return 1