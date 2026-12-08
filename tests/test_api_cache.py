"""Model list and asset caches of the client, with _request replaced (no network)."""

import asyncio
import importlib
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

_dir = Path(__file__).parents[1] / "custom_components" / "oneminai"
if "oneminai_t" not in sys.modules:
    _pkg = types.ModuleType("oneminai_t")
    _pkg.__path__ = [str(_dir)]
    sys.modules["oneminai_t"] = _pkg
api = importlib.import_module("oneminai_t.api")


def make_client(responses):
    """A client whose _request pops scripted answers (an Exception is raised)."""
    client = api.OneMinAIClient(None, "KEY", timeout=5)
    calls = []

    async def fake_request(method, url, payload=None, headers=None, form=None):
        calls.append((method, url))
        answer = responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client._request = fake_request
    return client, calls


MODELS = {"data": [{"id": "gpt-4o"}, {"id": "gpt-4o-mini"}, {"id": "gpt-4o"}]}


def test_model_list_is_fetched_once():
    client, calls = make_client([MODELS])

    async def go():
        first = await client.list_models()
        second = await client.list_models()
        return first, second

    first, second = asyncio.run(go())
    assert first == second == ["gpt-4o", "gpt-4o-mini"]
    assert len(calls) == 1


def test_callers_cannot_corrupt_the_cached_list():
    client, _ = make_client([MODELS])

    async def go():
        (await client.list_models()).insert(0, "custom")
        return await client.list_models()

    assert asyncio.run(go()) == ["gpt-4o", "gpt-4o-mini"]


def test_last_good_list_is_served_when_refresh_fails():
    client, calls = make_client([MODELS, api.OneMinAIError("boom")])

    async def go():
        await client.list_models()
        client._catalogs.clear()  # as if the TTL had elapsed
        return await client.list_models()

    assert asyncio.run(go()) == ["gpt-4o", "gpt-4o-mini"]
    assert len(calls) == 2


def test_error_without_previous_list_and_auth_errors_propagate():
    client, _ = make_client([api.OneMinAIError("boom")])
    with pytest.raises(api.OneMinAIError):
        asyncio.run(client.list_models())

    client, _ = make_client([MODELS, api.OneMinAIAuthError("bad key")])

    async def go():
        await client.list_models()
        client._catalogs.clear()
        await client.list_models()

    with pytest.raises(api.OneMinAIAuthError):
        asyncio.run(go())


def test_image_models_are_cached_too():
    answer = {
        "models": [
            {"modelId": "m1", "name": "M1", "status": "ACTIVE", "features": ["IMAGE_GENERATOR"]}
        ]
    }
    client, calls = make_client([answer])

    async def go():
        return await client.list_image_models(), await client.list_image_models()

    a, b = asyncio.run(go())
    assert a == b == {"m1": "M1"} and len(calls) == 1


def test_same_file_is_uploaded_once():
    client, calls = make_client(
        [
            {"asset": {"key": "images/a.jpg"}, "fileContent": {"uuid": "u1"}},
            {"asset": {"key": "images/b.jpg"}, "fileContent": {"uuid": "u2"}},
        ]
    )

    async def go():
        a1 = await client.upload_asset(b"same", "a.jpg", "image/jpeg")
        a2 = await client.upload_asset(b"same", "a.jpg", "image/jpeg")
        b = await client.upload_asset(b"other", "a.jpg", "image/jpeg")
        return a1, a2, b

    a1, a2, b = asyncio.run(go())
    assert a1 is a2 and a1.key == "images/a.jpg"
    assert b.key == "images/b.jpg"
    assert len(calls) == 2
