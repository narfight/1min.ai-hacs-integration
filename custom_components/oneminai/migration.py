"""Pure helpers to turn the v1 config entry options into v2 subentries."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .const import (
    CONF_IMAGE_MODEL,
    CONF_IMAGE_QUALITY,
    CONF_IMAGE_SIZE,
    CONF_MODEL,
    CONF_REQUEST_TIMEOUT,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_SUBENTRY_OPTIONS,
    DEFAULT_SUBENTRY_TITLES,
    SUBENTRY_AI_TASK_DATA,
    SUBENTRY_AI_TASK_EVALUATE,
    SUBENTRY_AI_TASK_IMAGE,
    SUBENTRY_CONVERSATION,
)

# v1 options that each specialisation inherits from.
_INHERITED: dict[str, tuple[str, ...]] = {
    SUBENTRY_CONVERSATION: tuple(DEFAULT_SUBENTRY_OPTIONS[SUBENTRY_CONVERSATION]),
    SUBENTRY_AI_TASK_DATA: (CONF_MODEL,),
    SUBENTRY_AI_TASK_EVALUATE: (CONF_MODEL,),
    SUBENTRY_AI_TASK_IMAGE: (CONF_IMAGE_MODEL, CONF_IMAGE_SIZE, CONF_IMAGE_QUALITY),
}


def legacy_subentries(
    options: Mapping[str, Any], entry_title: str
) -> list[tuple[str, str, dict[str, Any]]]:
    """Return ``(subentry_type, title, data)`` for every v2 subentry.

    Each one starts from the defaults and takes over the matching v1 option.
    The conversation keeps the entry title (its entity keeps its name).
    """
    result: list[tuple[str, str, dict[str, Any]]] = []
    for subentry_type, keys in _INHERITED.items():
        data = dict(DEFAULT_SUBENTRY_OPTIONS[subentry_type])
        data.update({key: options[key] for key in keys if key in options})
        title = (
            entry_title
            if subentry_type == SUBENTRY_CONVERSATION
            else DEFAULT_SUBENTRY_TITLES[subentry_type]
        )
        result.append((subentry_type, title, data))
    return result


def global_options(options: Mapping[str, Any]) -> dict[str, Any]:
    """Options that stay on the config entry (apply to the API client)."""
    return {
        CONF_REQUEST_TIMEOUT: options.get(CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT)
    }
