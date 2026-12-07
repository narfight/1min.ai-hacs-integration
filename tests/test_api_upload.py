"""upload_asset against a local fake 1min.ai server: pytest tests/ (needs aiohttp, pytest-asyncio-free)."""

import asyncio
import importlib
import sys
import types
from pathlib import Path

import pytest

aiohttp = pytest.importorskip("aiohttp")
from aiohttp import web  # noqa: E402

_dir = Path(__file__).parents[1] / "custom_components" / "oneminai"
_pkg = types.ModuleType("oneminai_t")
_pkg.__path__ = [str(_dir)]
sys.modules["oneminai_t"] = _pkg
api = importlib.import_module("oneminai_t.api")

SEEN = {}


async def assets(request):
    SEEN["api_key"] = request.headers.get("API-KEY")
    SEEN["ctype"] = request.headers.get("Content-Type", "")
    reader = await request.multipart()
    part = await reader.next()
    SEEN["field"], SEEN["filename"], SEEN["part_type"] = part.name, part.filename, part.headers.get("Content-Type")
    SEEN["body"] = await part.read()
    return web.json_response(
        {"asset": {"key": "images/x_snap.jpg"}, "fileContent": {"uuid": "uuid-1"}}
    )


async def run(coro_factory):
    app = web.Application()
    app.router.add_post("/api/assets", assets)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    api.ASSETS_ENDPOINT = f"http://127.0.0.1:{port}/api/assets"
    try:
        async with aiohttp.ClientSession() as session:
            return await coro_factory(api.OneMinAIClient(session, "KEY123", timeout=5))
    finally:
        await runner.cleanup()


def test_upload_asset_multipart():
    async def go(client):
        return await client.upload_asset(b"\xff\xd8jpegdata", "snap.jpg", "image/jpeg")

    res = asyncio.run(run(go))
    assert res.key == "images/x_snap.jpg" and res.file_id == "uuid-1"
    assert SEEN["api_key"] == "KEY123"
    assert SEEN["ctype"].startswith("multipart/form-data; boundary=")
    assert (SEEN["field"], SEEN["filename"], SEEN["part_type"]) == ("asset", "snap.jpg", "image/jpeg")
    assert SEEN["body"] == b"\xff\xd8jpegdata"
