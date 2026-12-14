"""Bird art issue reporting and per-bird prompt enrichment."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.events import BirdArtIssueReport
from app.models.player import Player
from app.services.card_art import (
    art_file_exists,
    build_card_art_prompt,
    get_art_file_path,
    queue_card_art_regeneration,
)
from app.services.game_data import BirdInfo, BirdInfoReport, game_data
from app.services.llm_engine import LLMImagePart, LLMMessage, LLMTextPart, query_llm_json


logger = logging.getLogger(__name__)


ISSUE_TYPE_LABELS: dict[str, str] = {
    "bird_traits": "错误鸟类特征",
    "behavior": "错误行为",
    "anomaly": "明显异常",
    "quality": "图片质量",
    "other": "其他",
}

DAILY_BIRD_ART_ISSUE_REPORT_LIMIT = 5
BIRD_ART_REPORT_STATUS_QUEUED = "queued"
BIRD_ART_REPORT_STATUS_RUNNING = "running"
BIRD_ART_REPORT_STATUS_DONE = "done"
BIRD_ART_REPORT_STATUS_FAILED = "failed"


def get_bird_info_path(bird_id: str) -> Path:
    """Return the JSON path that stores prompt guidance for one bird."""
    return get_settings().data_dir / "birds" / bird_id / "info.json"


def _build_asset_key(bird_id: str, behavior_id: str, template_number: int) -> str:
    return f"{bird_id}-{behavior_id}-{template_number}"


def _dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in values:
        normalized = value.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(normalized)
    return deduped


def _coerce_string(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _coerce_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    items = cast(list[object], value)
    strings: list[str] = []
    for item in items:
        if isinstance(item, str):
            strings.append(item)
    return _dedupe_strings(strings)


def _build_issue_analysis_messages(
    player: Player,
    bird_id: str,
    behavior_id: str,
    template_number: int,
    issue_type: str,
    description: str,
    image_bytes: bytes,
) -> list[LLMMessage]:
    bird = game_data.birds[bird_id]
    behavior = game_data.behaviors[behavior_id]
    existing_info = game_data.bird_info.get(bird_id)
    existing_prompt_hint = existing_info.prompt_hint if existing_info else ""
    existing_behavior_note = ""
    if existing_info is not None:
        existing_behavior_note = existing_info.behavior_notes.get(behavior_id, "")

    system_prompt = (
        "你是严谨的中国鸟类形态纠错助手。"
        "请结合鸟名、行为、玩家描述与当前图片，输出适合后续绘图提示词使用的中文 JSON 对象。"
        "只输出 JSON，不要 markdown，不要额外解释。"
        "如果无法确定某些细节，就忽略它，不要编造。"
    )

    user_prompt = "\n".join([
        f"鸟类中文名：{bird.name_cn}",
        f"鸟类英文名：{bird.name_en}",
        f"学名：{bird.scientific_name}",
        f"当前动作：{behavior.name_cn}",
        f"模板编号：{template_number}",
        f"报错类型：{ISSUE_TYPE_LABELS[issue_type]}",
        f"玩家描述：{description or '未填写额外描述'}",
        f"历史形态提示：{existing_prompt_hint or '无'}",
        f"历史动作提示：{existing_behavior_note or '无'}",
        f"报告玩家：{player.username}",
        "请返回如下 JSON 字段：",
        '{"appearance_summary":"一句话总结","key_traits":["短语1","短语2"],"prompt_hint":"适合放进绘图提示词的中文描述","behavior_guidance":"当前动作的纠正描述，可为空字符串","analysis_summary":"本次问题判断"}',
    ])

    return [
        LLMMessage(role="system", parts=[LLMTextPart(system_prompt)]),
        LLMMessage(
            role="user",
            parts=[
                LLMTextPart(user_prompt),
                LLMImagePart(image_bytes),
            ],
        ),
    ]


def _merge_bird_info(
    bird_id: str,
    issue_type: str,
    description: str,
    behavior_id: str,
    template_number: int,
    reporter: str,
    analysis: dict[str, Any],
) -> BirdInfo:
    bird = game_data.birds[bird_id]
    existing_info = game_data.bird_info.get(bird_id)
    appearance_summary = _coerce_string(analysis.get("appearance_summary"))
    prompt_hint = _coerce_string(analysis.get("prompt_hint"))
    behavior_guidance = _coerce_string(analysis.get("behavior_guidance"))
    analysis_summary = _coerce_string(analysis.get("analysis_summary"))
    key_traits = _coerce_string_list(analysis.get("key_traits"))

    merged_traits = _dedupe_strings([
        *(existing_info.key_traits if existing_info else []),
        *key_traits,
    ])[:16]
    behavior_notes = dict(existing_info.behavior_notes) if existing_info else {}
    if behavior_guidance:
        behavior_notes[behavior_id] = behavior_guidance

    report = BirdInfoReport(
        reported_at=datetime.now(UTC).isoformat(),
        reporter=reporter,
        issue_type=issue_type,
        description=description,
        behavior_id=behavior_id,
        template_number=template_number,
        image_file=f"{behavior_id}-{template_number}.png",
        analysis_summary=analysis_summary,
        extracted_traits=key_traits,
    )
    reports = [*(existing_info.reports if existing_info else []), report][-20:]

    return BirdInfo(
        bird_id=bird_id,
        bird_name_cn=bird.name_cn,
        appearance_summary=appearance_summary or (existing_info.appearance_summary if existing_info else ""),
        key_traits=merged_traits,
        prompt_hint=prompt_hint or (existing_info.prompt_hint if existing_info else ""),
        behavior_notes=behavior_notes,
        updated_at=datetime.now(UTC).isoformat(),
        reports=reports,
    )


def _write_bird_info(info: BirdInfo) -> None:
    path = get_bird_info_path(info.bird_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(info)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


async def _count_daily_reports(
    session: AsyncSession,
    player_id: int,
    now: datetime,
) -> int:
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    next_day_start = day_start + timedelta(days=1)
    result = await session.execute(
        select(func.count(BirdArtIssueReport.id)).where(
            BirdArtIssueReport.player_id == player_id,
            BirdArtIssueReport.reported_at >= day_start,
            BirdArtIssueReport.reported_at < next_day_start,
        )
    )
    return int(result.scalar_one())


async def report_bird_art_issue(
    session: AsyncSession,
    player: Player,
    bird_id: str,
    behavior_id: str,
    template_number: int,
    issue_type: str,
    description: str,
) -> dict[str, Any]:
    """Accept a reported card-art issue and enqueue it for async processing."""
    settings = get_settings()
    normalized_description = description.strip()
    if not settings.ai_image_enabled:
        raise ValueError("图片生成服务已停止，暂不接受图片纠错报告")
    if not settings.llm_enabled:
        raise ValueError("图片纠错分析功能暂未开启")
    if bird_id not in game_data.birds:
        raise ValueError("Unknown bird id")
    if behavior_id not in game_data.behaviors:
        raise ValueError("Unknown behavior id")
    if issue_type not in ISSUE_TYPE_LABELS:
        raise ValueError("Unknown issue type")
    if template_number not in (1, 2, 3):
        raise ValueError("template_number must be between 1 and 3")
    if behavior_id not in game_data.birds[bird_id].behaviors:
        raise ValueError("Behavior does not belong to the selected bird")
    if not art_file_exists(bird_id, behavior_id, template_number):
        raise ValueError("The selected image is not ready yet")

    now = datetime.now(UTC).replace(tzinfo=None)
    daily_report_count = await _count_daily_reports(session, player.id, now)
    if daily_report_count >= DAILY_BIRD_ART_ISSUE_REPORT_LIMIT:
        raise ValueError(
            f"今天最多只能提交 {DAILY_BIRD_ART_ISSUE_REPORT_LIMIT} 条图片错误报告，请明天再来提交"
        )

    existing_info = game_data.bird_info.get(bird_id)
    session.add(BirdArtIssueReport(
        player_id=player.id,
        bird_id=bird_id,
        behavior_id=behavior_id,
        template_number=template_number,
        issue_type=issue_type,
        description=normalized_description,
        status=BIRD_ART_REPORT_STATUS_QUEUED,
        reported_at=now,
    ))
    return {
        "message": f"已提交 {game_data.birds[bird_id].name_cn} 的图片问题，后台将异步分析并重新生成图片",
        "asset_key": _build_asset_key(bird_id, behavior_id, template_number),
        "bird_id": bird_id,
        "prompt_hint": existing_info.prompt_hint if existing_info else "",
        "traits_saved": len(existing_info.key_traits) if existing_info else 0,
    }



async def process_bird_art_issue_reports(session: AsyncSession) -> int:
    """Analyze one queued bird-art issue report and enqueue a rerender."""
    settings = get_settings()
    if not settings.ai_image_enabled or not settings.llm_enabled:
        return 0

    result = await session.execute(
        select(BirdArtIssueReport)
        .where(BirdArtIssueReport.status == BIRD_ART_REPORT_STATUS_QUEUED)
        .order_by(BirdArtIssueReport.reported_at, BirdArtIssueReport.id)
        .limit(1)
    )
    report = result.scalar_one_or_none()
    if report is None:
        return 0

    report.status = BIRD_ART_REPORT_STATUS_RUNNING
    report.error_message = None
    await session.commit()

    try:
        player_result = await session.execute(
            select(Player).where(Player.id == report.player_id)
        )
        player = player_result.scalar_one_or_none()
        if player is None:
            raise ValueError("Reporting player no longer exists")
        if not art_file_exists(report.bird_id, report.behavior_id, report.template_number):
            raise ValueError("The selected image is not ready yet")

        image_path = get_art_file_path(report.bird_id, report.behavior_id, report.template_number)
        image_bytes = image_path.read_bytes()
        normalized_description = report.description.strip()
        analysis = await query_llm_json(
            _build_issue_analysis_messages(
                player,
                report.bird_id,
                report.behavior_id,
                report.template_number,
                report.issue_type,
                normalized_description,
                image_bytes,
            )
        )
        bird_info = _merge_bird_info(
            report.bird_id,
            report.issue_type,
            normalized_description,
            report.behavior_id,
            report.template_number,
            player.username,
            analysis,
        )
        _write_bird_info(bird_info)
        game_data.reload_bird_info(report.bird_id)

        asset = await queue_card_art_regeneration(
            session,
            report.bird_id,
            report.behavior_id,
            report.template_number,
            build_card_art_prompt(report.bird_id, report.behavior_id),
        )
        report.status = BIRD_ART_REPORT_STATUS_DONE
        report.error_message = None
        report.processed_at = datetime.now(UTC).replace(tzinfo=None)
        await session.commit()
        logger.info(
            "Processed bird art issue report %d and queued rerender for %s",
            report.id,
            asset.asset_key,
        )
    except Exception:
        await session.rollback()
        report.status = BIRD_ART_REPORT_STATUS_FAILED
        report.error_message = "图片纠错分析失败，请稍后重试"
        report.processed_at = datetime.now(UTC).replace(tzinfo=None)
        await session.commit()
        logger.exception("Bird art issue report %d processing failed", report.id)

    return 1


async def retry_failed_bird_art_issue_reports(session: AsyncSession) -> int:
    """Reset failed bird-art issue reports so the AI loop can retry them later."""
    settings = get_settings()
    if not settings.ai_image_enabled or not settings.llm_enabled:
        return 0

    result = await session.execute(
        select(BirdArtIssueReport)
        .where(BirdArtIssueReport.status == BIRD_ART_REPORT_STATUS_FAILED)
        .order_by(BirdArtIssueReport.reported_at)
    )
    reports = result.scalars().all()
    count = 0
    for report in reports:
        report.status = BIRD_ART_REPORT_STATUS_QUEUED
        report.error_message = None
        report.processed_at = None
        count += 1

    if count > 0:
        logger.info("Requeued %d failed bird art issue reports", count)
    return count
