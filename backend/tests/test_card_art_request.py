"""Contract tests for the Doubao Seedream image-generation request."""

import base64
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.card_art import call_doubao_api


class CardArtRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_uses_current_seedream_model_and_supported_parameters(self) -> None:
        image_bytes = b"png-bytes"
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {
            "data": [{"b64_json": base64.b64encode(image_bytes).decode("ascii")}]
        }

        client = MagicMock()
        client.__aenter__ = AsyncMock(return_value=client)
        client.__aexit__ = AsyncMock(return_value=None)
        client.post = AsyncMock(return_value=response)

        with patch("app.services.card_art.httpx.AsyncClient", return_value=client):
            result = await call_doubao_api("bird prompt", "test-api-key")

        self.assertEqual(result, image_bytes)
        kwargs = client.post.await_args.kwargs
        self.assertEqual(
            kwargs["json"],
            {
                "model": "doubao-seedream-4-0-260415",
                "prompt": "bird prompt",
                "size": "2K",
                "sequential_image_generation": "disabled",
                "stream": False,
                "response_format": "b64_json",
                "watermark": False,
            },
        )
