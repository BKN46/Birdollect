"""Equipment art generation service using Doubao Seedream API.

Handles the async equipment image pipeline:
1. Create EquipmentArtAsset + EquipmentArtRenderJob when shop items are first loaded
2. Background loop picks up queued jobs and calls Doubao API
3. Images saved to data/equipment/{equipment_id}.png
4. Static URLs are derived from the path convention and pushed to the frontend
"""

from datetime import UTC, datetime
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.events import EquipmentArtAsset, EquipmentArtRenderJob
from app.services.card_art import call_doubao_api, compress_generated_png
from app.services.game_data import Equipment, game_data
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)


def get_equipment_art_dir() -> Path:
    """Return the equipment art directory, creating it if needed."""
    art_dir = get_settings().data_dir / "equipment"
    art_dir.mkdir(parents=True, exist_ok=True)
    return art_dir


def get_equipment_art_filename(equipment_id: str) -> str:
    """Return the filename for an equipment art image."""
    return f"{equipment_id}.png"


def get_equipment_art_static_url(equipment_id: str) -> str:
    """Derive the static URL for an equipment art image from its path convention."""
    return f"/data/equipment/{equipment_id}.png"


def equipment_art_file_exists(equipment_id: str) -> bool:
    """Check if the equipment art file exists on disk."""
    path = get_equipment_art_dir() / get_equipment_art_filename(equipment_id)
    return path.is_file()


def _get_equipment_type_label(item: Equipment) -> str:
    """Return the human-readable type label used in the AI prompt."""
    if item.slot == "camera":
        return "相机"
    if item.slot == "lens":
        return "镜头"
    if item.slot == "clothing":
        return "户外服装"
    if item.slot == "backpack":
        return "背包"
    if item.slot == "vehicle":
        return "载具"
    if item.slot == "hard_drive":
        return "硬盘"
    if item.slot == "supply":
        if "storage_bonus" in item.stats or "storage_capacity" in item.stats:
            return "存储卡"
        if "battery_bonus" in item.stats:
            return "备用电池"
        if "food_bonus" in item.stats:
            return "便携食物"
    return "装备"


def _build_prompt(item: Equipment) -> str:
    """Build the AI prompt for a specific equipment item."""
    prompt = (
        f"生成一张{item.name_cn}{_get_equipment_type_label(item)}的手绘风格的彩色图片，"
        "不添加任何文字，正侧面45度视角，背景白色"
    )
    if item.slot == "camera":
        prompt += "，不带镜头"
    return prompt


def build_equipment_art_prompt(equipment_id: str) -> str:
    """Public wrapper for generating the default equipment-art prompt."""
    item = game_data.equipment.get(equipment_id)
    if item is None:
        raise ValueError(f"Unknown equipment id: {equipment_id}")
    return _build_prompt(item)


async def _has_pending_render_job(session: AsyncSession, asset_id: int) -> bool:
    """Return whether the asset already has a queued or running render job."""
    result = await session.execute(
        select(EquipmentArtRenderJob.id).where(
            EquipmentArtRenderJob.asset_id == asset_id,
            EquipmentArtRenderJob.status.in_(("queued", "running")),
        )
    )
    return result.scalar_one_or_none() is not None


async def _queue_render_job_for_asset(
    session: AsyncSession,
    asset: EquipmentArtAsset,
    *,
    reason: str,
) -> bool:
    """Queue a render job for an existing asset if no active job exists."""
    if await _has_pending_render_job(session, asset.id):
        return False

    item = game_data.equipment.get(asset.equipment_id)
    if item is None:
        return False

    session.add(
        EquipmentArtRenderJob(
            asset_id=asset.id,
            status="queued",
            prompt=_build_prompt(item),
        )
    )
    logger.warning("Queued equipment art render for %s: %s", asset.asset_key, reason)
    return True


async def queue_missing_equipment_art_renders(session: AsyncSession) -> int:
    """Queue regeneration jobs for equipment assets whose file is missing."""
    result = await session.execute(
        select(EquipmentArtAsset).order_by(EquipmentArtAsset.created_at)
    )
    assets = result.scalars().all()

    queued = 0
    for asset in assets:
        if equipment_art_file_exists(asset.equipment_id):
            if asset.status != "ready":
                asset.status = "ready"
            continue

        asset.status = "preparing"
        asset.completed_at = None
        if await _queue_render_job_for_asset(
            session,
            asset,
            reason="art file missing on disk",
        ):
            queued += 1

    return queued


async def ensure_equipment_art(
    session: AsyncSession,
    equipment_id: str,
) -> EquipmentArtAsset:
    """Ensure an EquipmentArtAsset exists for the given equipment item."""
    item = game_data.equipment.get(equipment_id)
    if item is None:
        raise ValueError(f"Unknown equipment id: {equipment_id}")

    result = await session.execute(
        select(EquipmentArtAsset).where(EquipmentArtAsset.asset_key == equipment_id)
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        if equipment_art_file_exists(equipment_id):
            if existing.status != "ready":
                existing.status = "ready"
            return existing

        existing.status = "preparing"
        existing.completed_at = None
        await _queue_render_job_for_asset(
            session,
            existing,
            reason="asset referenced but image file is missing",
        )
        return existing

    asset = EquipmentArtAsset(
        equipment_id=equipment_id,
        asset_key=equipment_id,
        status="preparing",
    )
    session.add(asset)
    await session.flush()

    session.add(
        EquipmentArtRenderJob(
            asset_id=asset.id,
            status="queued",
            prompt=_build_prompt(item),
        )
    )

    logger.info("Queued equipment art render: %s", equipment_id)
    return asset


async def queue_equipment_art_regeneration(
    session: AsyncSession,
    equipment_id: str,
    prompt: str | None = None,
) -> EquipmentArtAsset:
    """Queue a fresh equipment-art render job that overwrites the existing file."""
    asset = await ensure_equipment_art(session, equipment_id)
    asset.status = "preparing"
    asset.completed_at = None

    session.add(
        EquipmentArtRenderJob(
            asset_id=asset.id,
            status="queued",
            prompt=prompt.strip() if prompt and prompt.strip() else build_equipment_art_prompt(equipment_id),
        )
    )
    logger.info("Queued equipment art regeneration: %s", asset.asset_key)
    return asset


async def process_equipment_render_jobs(session: AsyncSession) -> int:
    """Process queued equipment render jobs. Returns the number of jobs processed."""
    settings = get_settings()
    if not settings.ai_image_enabled:
        return 0

    result = await session.execute(
        select(EquipmentArtRenderJob)
        .where(EquipmentArtRenderJob.status == "queued")
        .order_by(EquipmentArtRenderJob.created_at)
        .limit(1)
    )
    job = result.scalar_one_or_none()
    if job is None:
        repaired = await queue_missing_equipment_art_renders(session)
        if repaired <= 0:
            return 0
        result = await session.execute(
            select(EquipmentArtRenderJob)
            .where(EquipmentArtRenderJob.status == "queued")
            .order_by(EquipmentArtRenderJob.created_at)
            .limit(1)
        )
        job = result.scalar_one_or_none()
    if job is None:
        return 0

    asset_result = await session.execute(
        select(EquipmentArtAsset).where(EquipmentArtAsset.id == job.asset_id)
    )
    asset = asset_result.scalar_one_or_none()
    if asset is None:
        job.status = "failed"
        job.error_message = "Asset not found"
        job.completed_at = datetime.now(UTC)
        await session.commit()
        return 1

    job.status = "running"
    await session.commit()

    try:
        image_bytes = await call_doubao_api(
            prompt=job.prompt,
            api_key=settings.ai_image_api_key,
        )
        compressed_png = compress_generated_png(image_bytes)

        image_path = get_equipment_art_dir() / get_equipment_art_filename(asset.equipment_id)
        image_path.write_bytes(compressed_png)

        asset.status = "ready"
        asset.completed_at = datetime.now(UTC)
        job.status = "done"
        job.completed_at = datetime.now(UTC)

        await session.commit()

        image_url = get_equipment_art_url_if_ready(asset.equipment_id)
        logger.info("Equipment art render complete: %s -> %s", asset.asset_key, image_url)

        await ws_manager.broadcast({
            "type": "equipment_art_ready",
            "data": {
                "equipment_id": asset.equipment_id,
                "image_url": image_url,
            },
        })

    except Exception as exc:
        await session.rollback()
        job.status = "failed"
        job.error_message = str(exc)[:500]
        job.completed_at = datetime.now(UTC)
        asset.status = "failed"
        asset.completed_at = None
        await session.commit()
        logger.error("Equipment art render failed for %s: %s", asset.asset_key, exc)

    return 1


def get_equipment_art_url_if_ready(equipment_id: str) -> str | None:
    """Return the static URL for an equipment art image if the file exists on disk."""
    path = get_equipment_art_dir() / get_equipment_art_filename(equipment_id)
    if path.is_file():
        return f"{get_equipment_art_static_url(equipment_id)}?v={path.stat().st_mtime_ns}"
    return None


async def retry_failed_equipment_jobs(session: AsyncSession) -> int:
    """Reset the most recent failed equipment-art jobs back to queued."""
    result = await session.execute(
        select(EquipmentArtRenderJob)
        .where(EquipmentArtRenderJob.status == "failed")
        .order_by(EquipmentArtRenderJob.created_at.desc())
    )
    jobs = result.scalars().all()
    count = 0
    seen_assets: set[int] = set()

    for job in jobs:
        if job.asset_id in seen_assets:
            continue
        seen_assets.add(job.asset_id)

        asset_result = await session.execute(
            select(EquipmentArtAsset).where(EquipmentArtAsset.id == job.asset_id)
        )
        asset = asset_result.scalar_one_or_none()
        if asset is None:
            continue
        if equipment_art_file_exists(asset.equipment_id):
            continue
        if await _has_pending_render_job(session, asset.id):
            continue

        job.status = "queued"
        job.error_message = None
        job.completed_at = None
        asset.status = "preparing"
        asset.completed_at = None
        count += 1

    return count