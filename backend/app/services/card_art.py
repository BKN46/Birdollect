"""Card art generation service using Doubao (豆包) Seedream API.

Handles the async AI image pipeline:
1. Create CardArtAsset + CardArtRenderJob when a new template is first obtained
2. Background loop picks up queued jobs and calls Doubao API
3. Images saved to data/birds/{bird_id}/{behavior_id}-{template}.png
4. Asset status updated, WebSocket push sent

Image path convention (no URL stored in DB):
  data/birds/{bird_id}/{behavior_id}-{template_number}.png
  Served at: /data/birds/{bird_id}/{behavior_id}-{template_number}.png
"""

import base64
import logging
from io import BytesIO
from datetime import UTC, datetime
from pathlib import Path

import httpx
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.events import CardArtAsset, CardArtRenderJob
from app.services.game_data import game_data
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)

DOUBAO_MODEL = "doubao-seedream-5-0-260128"
DOUBAO_IMAGE_SIZE = "2400x1600"
OUTPUT_IMAGE_SIZE = (600, 400)


def _build_prompt(bird_name_cn: str, behavior_name_cn: str) -> str:
    """Build the image generation prompt per design.md Section 11.1."""
    return (
        f"生成一张生物学家手绘风格的{bird_name_cn}正在{behavior_name_cn}"
        f"的彩色图片，不要包含文字，侧面视角，背景白色"
    )


def _compress_generated_png(image_bytes: bytes) -> bytes:
    """Downscale the generated image to 600x400 and store it as optimized PNG."""
    with Image.open(BytesIO(image_bytes)) as image:
        fitted = ImageOps.fit(
            image.convert("RGB"),
            OUTPUT_IMAGE_SIZE,
            method=Image.Resampling.LANCZOS,
        )
        output = BytesIO()
        fitted.save(output, format="PNG", optimize=True, compress_level=9)
        return output.getvalue()


def compress_generated_png(image_bytes: bytes) -> bytes:
    """Public wrapper for image downscaling used by multiple art pipelines."""
    return _compress_generated_png(image_bytes)


def get_bird_art_dir(bird_id: str) -> Path:
    """Return the art directory for a specific bird, creating it if needed."""
    art_dir = get_settings().data_dir / "birds" / bird_id
    art_dir.mkdir(parents=True, exist_ok=True)
    return art_dir


def get_art_filename(behavior_id: str, template_number: int) -> str:
    """Return the filename for a card art image."""
    return f"{behavior_id}-{template_number}.png"


def get_art_static_url(bird_id: str, behavior_id: str, template_number: int) -> str:
    """Derive the static URL for a card art image from its path convention."""
    return f"/data/birds/{bird_id}/{behavior_id}-{template_number}.png"


def art_file_exists(bird_id: str, behavior_id: str, template_number: int) -> bool:
    """Check if the art file exists on disk."""
    path = get_bird_art_dir(bird_id) / get_art_filename(behavior_id, template_number)
    return path.is_file()


def _build_asset_key(bird_id: str, behavior_id: str, template_number: int) -> str:
    """Build the canonical asset key for a bird art image."""
    return f"{bird_id}-{behavior_id}-{template_number}"


def _build_prompt_for_asset(bird_id: str, behavior_id: str) -> str:
    """Build the render prompt for a specific art asset."""
    bird = game_data.birds.get(bird_id)
    behavior = game_data.behaviors.get(behavior_id)
    bird_name = bird.name_cn if bird else bird_id
    behavior_name = behavior.name_cn if behavior else behavior_id
    return _build_prompt(bird_name, behavior_name)


async def _has_pending_render_job(session: AsyncSession, asset_id: int) -> bool:
    """Return whether the asset already has a queued or running render job."""
    result = await session.execute(
        select(CardArtRenderJob.id).where(
            CardArtRenderJob.asset_id == asset_id,
            CardArtRenderJob.status.in_(("queued", "running")),
        )
    )
    return result.scalar_one_or_none() is not None


async def _queue_render_job_for_asset(
    session: AsyncSession,
    asset: CardArtAsset,
    *,
    reason: str,
) -> bool:
    """Queue a render job for an existing asset if no active job exists."""
    if await _has_pending_render_job(session, asset.id):
        return False

    session.add(
        CardArtRenderJob(
            asset_id=asset.id,
            status="queued",
            prompt=_build_prompt_for_asset(asset.bird_id, asset.behavior_id),
        )
    )
    logger.warning("Queued art render for %s: %s", asset.asset_key, reason)
    return True


async def queue_missing_art_renders(session: AsyncSession) -> int:
    """Queue regeneration jobs for assets whose DB row exists but file is missing."""
    result = await session.execute(select(CardArtAsset).order_by(CardArtAsset.created_at))
    assets = result.scalars().all()

    queued = 0
    for asset in assets:
        if art_file_exists(asset.bird_id, asset.behavior_id, asset.template_number):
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


async def ensure_card_art(
    session: AsyncSession,
    bird_id: str,
    behavior_id: str,
    template_number: int,
) -> CardArtAsset:
    """Ensure a CardArtAsset exists for the given template.

    If the asset doesn't exist, creates it with status='preparing'
    and queues a render job. Returns the asset in either case.
    """
    asset_key = _build_asset_key(bird_id, behavior_id, template_number)

    result = await session.execute(
        select(CardArtAsset).where(CardArtAsset.asset_key == asset_key)
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        if art_file_exists(bird_id, behavior_id, template_number):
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

    # Create new asset
    asset = CardArtAsset(
        bird_id=bird_id,
        behavior_id=behavior_id,
        template_number=template_number,
        asset_key=asset_key,
        status="preparing",
    )
    session.add(asset)
    await session.flush()

    # Queue render job
    job = CardArtRenderJob(
        asset_id=asset.id,
        status="queued",
        prompt=_build_prompt_for_asset(bird_id, behavior_id),
    )
    session.add(job)

    logger.info("Queued art render: %s", asset_key)
    return asset


async def process_render_jobs(session: AsyncSession) -> int:
    """Process queued render jobs. Returns the number of jobs processed."""
    settings = get_settings()
    if not settings.ai_image_enabled:
        return 0

    # Fetch queued jobs (process one at a time to be gentle on the API)
    result = await session.execute(
        select(CardArtRenderJob)
        .where(CardArtRenderJob.status == "queued")
        .order_by(CardArtRenderJob.created_at)
        .limit(1)
    )
    job = result.scalar_one_or_none()
    if job is None:
        repaired = await queue_missing_art_renders(session)
        if repaired <= 0:
            return 0
        result = await session.execute(
            select(CardArtRenderJob)
            .where(CardArtRenderJob.status == "queued")
            .order_by(CardArtRenderJob.created_at)
            .limit(1)
        )
        job = result.scalar_one_or_none()
    if job is None:
        return 0

    # Fetch the associated asset
    asset_result = await session.execute(
        select(CardArtAsset).where(CardArtAsset.id == job.asset_id)
    )
    asset = asset_result.scalar_one_or_none()
    if asset is None:
        job.status = "failed"
        job.error_message = "Asset not found"
        job.completed_at = datetime.now(UTC)
        return 1

    # Mark as running
    job.status = "running"
    await session.flush()

    try:
        image_bytes = await _call_doubao_api(
            prompt=job.prompt,
            api_key=settings.ai_image_api_key,
        )
        compressed_png = _compress_generated_png(image_bytes)

        # Save image to data/birds/{bird_id}/{behavior_id}-{template}.png
        bird_dir = get_bird_art_dir(asset.bird_id)
        filename = get_art_filename(asset.behavior_id, asset.template_number)
        image_path = bird_dir / filename
        image_path.write_bytes(compressed_png)

        # Update asset status (no URL stored — derived from path convention)
        asset.status = "ready"
        asset.completed_at = datetime.now(UTC)

        # Update job
        job.status = "done"
        job.completed_at = datetime.now(UTC)

        image_url = get_art_static_url(asset.bird_id, asset.behavior_id, asset.template_number)
        logger.info("Art render complete: %s -> %s", asset.asset_key, image_url)

        # Push art_ready to all connected players
        await ws_manager.broadcast({
            "type": "art_ready",
            "data": {
                "asset_key": asset.asset_key,
                "image_url": image_url,
            },
        })

    except Exception as e:
        job.status = "failed"
        job.error_message = str(e)[:500]
        job.completed_at = datetime.now(UTC)
        asset.status = "failed"

        logger.error("Art render failed for %s: %s", asset.asset_key, e)

    return 1


async def _call_doubao_api(prompt: str, api_key: str) -> bytes:
    """Call the Doubao Seedream image generation API and return image bytes."""
    settings = get_settings()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "model": DOUBAO_MODEL,
        "prompt": prompt,
        "size": DOUBAO_IMAGE_SIZE,
        "sequential_image_generation": "disabled",
        "stream": False,
        "response_format": "b64_json",
        "watermark": False,
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            settings.ai_image_api_url,
            json=payload,
            headers=headers,
        )

    if response.status_code != 200:
        raise RuntimeError(
            f"Doubao API returned {response.status_code}: {response.text[:300]}"
        )

    data = response.json()
    try:
        b64_json = data["data"][0]["b64_json"]
    except (KeyError, IndexError) as e:
        raise RuntimeError(f"Unexpected Doubao response structure: {e}") from e

    return base64.b64decode(b64_json)


async def call_doubao_api(prompt: str, api_key: str) -> bytes:
    """Public wrapper for the Doubao image-generation call."""
    return await _call_doubao_api(prompt, api_key)


def get_art_url_if_ready(
    bird_id: str,
    behavior_id: str,
    template_number: int,
) -> str | None:
    """Return the static URL for a card art image if the file exists on disk."""
    if art_file_exists(bird_id, behavior_id, template_number):
        return get_art_static_url(bird_id, behavior_id, template_number)
    return None


async def retry_failed_jobs(session: AsyncSession) -> int:
    """Reset failed jobs back to queued for retry. Returns count reset."""
    result = await session.execute(
        select(CardArtRenderJob).where(CardArtRenderJob.status == "failed")
    )
    jobs = result.scalars().all()
    count = 0
    for job in jobs:
        job.status = "queued"
        job.error_message = None
        job.completed_at = None
        count += 1

        # Also reset the asset status
        asset_result = await session.execute(
            select(CardArtAsset).where(CardArtAsset.id == job.asset_id)
        )
        asset = asset_result.scalar_one_or_none()
        if asset:
            asset.status = "preparing"

    return count
