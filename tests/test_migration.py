"""v1 options -> v2 subentries mapping (pure, no Home Assistant): pytest tests/"""

import importlib
import sys
import types
from pathlib import Path

_dir = Path(__file__).parents[1] / "custom_components" / "oneminai"
if "oneminai_t" not in sys.modules:
    _pkg = types.ModuleType("oneminai_t")
    _pkg.__path__ = [str(_dir)]
    sys.modules["oneminai_t"] = _pkg
mig = importlib.import_module("oneminai_t.migration")
const = importlib.import_module("oneminai_t.const")

V1 = {
    "model": "gpt-5-mini",
    "system_prompt": "Réponds en français.",
    "local_control": False,
    "web_search": True,
    "num_of_site": 5,
    "max_word": 2000,
    "history_limit": 20,
    "request_timeout": 90,
    "image_model": "flux-2-pro",
    "image_size": "1536x1024",
    "image_quality": "high",
}


def by_type(result):
    return {t: (title, data) for t, title, data in result}


def test_each_specialisation_gets_only_its_own_options():
    res = by_type(mig.legacy_subentries(V1, "1min.ai"))
    assert set(res) == {"conversation", "ai_task_data", "ai_task_image", "ai_task_evaluate"}

    title, conv = res["conversation"]
    assert title == "1min.ai"  # keeps the entry title, so its entity keeps its name
    assert conv == {k: V1[k] for k in (
        "model", "system_prompt", "local_control", "web_search",
        "num_of_site", "max_word", "history_limit")}

    assert res["ai_task_data"][1] == {"model": "gpt-5-mini"}
    assert res["ai_task_evaluate"][1] == {"model": "gpt-5-mini"}
    # the image agent has no chat option, the decision agent has no image option
    assert res["ai_task_image"][1] == {
        "image_model": "flux-2-pro", "image_size": "1536x1024", "image_quality": "high"}
    assert not any(k.startswith("image") for k in res["ai_task_evaluate"][1])


def test_missing_v1_options_fall_back_to_defaults():
    res = by_type(mig.legacy_subentries({}, "X"))
    assert res["conversation"][1] == const.DEFAULT_CONVERSATION_OPTIONS
    assert res["ai_task_image"][1] == const.DEFAULT_AI_TASK_IMAGE_OPTIONS
    assert res["ai_task_data"][1] is not const.DEFAULT_AI_TASK_DATA_OPTIONS  # copy


def test_only_timeout_stays_global():
    assert mig.global_options(V1) == {"request_timeout": 90}
    assert mig.global_options({}) == {"request_timeout": const.DEFAULT_REQUEST_TIMEOUT}
