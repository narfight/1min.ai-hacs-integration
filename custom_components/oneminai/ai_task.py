"""AI Task platform for 1min.ai (generate_data and generate_image)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from homeassistant.components import ai_task, conversation
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import llm
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OneMinAIConfigEntry
from .api import OneMinAIAuthError, OneMinAIClient, OneMinAIError
from .const import (
    CONF_IMAGE_MODEL,
    CONF_IMAGE_QUALITY,
    CONF_IMAGE_SIZE,
    CONF_MODEL,
    DEFAULT_IMAGE_MODEL,
    DEFAULT_IMAGE_QUALITY,
    DEFAULT_IMAGE_SIZE,
    DEFAULT_MODEL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OneMinAIConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the AI Task entity."""
    async_add_entities([OneMinAITaskEntity(entry)])


def _structure_to_json_schema(
    structure: Any, chat_log: conversation.ChatLog
) -> dict[str, Any]:
    """Convert the task structure (a voluptuous/probatio schema) to JSON schema."""
    serializer = (
        chat_log.llm_api.custom_serializer
        if chat_log.llm_api
        else llm.selector_serializer
    )
    try:
        import probatio  # noqa: PLC0415

        return probatio.to_openapi(
            structure, custom_serializer=serializer, openapi_version="3.1.0"
        )
    except ImportError:  # Home Assistant < 2026.9
        from voluptuous_openapi import convert  # noqa: PLC0415

        return convert(structure, custom_serializer=serializer)


def _parse_json(text: str) -> Any:
    """Parse a JSON answer, tolerating code fences and surrounding prose."""
    text = text.strip()
    if match := _FENCE_RE.match(text):
        text = match.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


class OneMinAITaskEntity(ai_task.AITaskEntity):
    """1min.ai AI Task entity.

    1min.ai has no native structured output: the JSON schema is put in the
    prompt and the answer is parsed. Attachments and evaluation are not
    supported.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "ai_task_data"
    _attr_supported_features = (
        ai_task.AITaskEntityFeature.GENERATE_DATA
        | ai_task.AITaskEntityFeature.GENERATE_IMAGE
    )

    def __init__(self, entry: OneMinAIConfigEntry) -> None:
        """Initialize the entity."""
        self._entry = entry
        self._client: OneMinAIClient = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_ai_task"
        self._attr_device_info = dr.DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="1min.ai",
            entry_type=dr.DeviceEntryType.SERVICE,
        )

    async def _async_generate_data(
        self,
        task: ai_task.GenDataTask,
        chat_log: conversation.ChatLog,
    ) -> ai_task.GenDataTaskResult:
        """Handle a generate data task (single stateless request)."""
        parts: list[str] = []
        if system := next(
            (
                content.content
                for content in chat_log.content
                if isinstance(content, conversation.SystemContent)
            ),
            None,
        ):
            parts.append(f"[System instructions: {system}]")
        parts.append(task.instructions)
        if task.structure:
            schema = _structure_to_json_schema(task.structure, chat_log)
            parts.append(
                "Reply with ONLY a JSON object that matches this JSON schema. "
                "No markdown, no code fence, no text before or after.\n"
                f"{json.dumps(schema, ensure_ascii=False)}"
            )

        try:
            text = await self._client.chat(
                prompt="\n\n".join(parts),
                model=self._entry.options.get(CONF_MODEL, DEFAULT_MODEL),
            )
        except OneMinAIAuthError as err:
            self._entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": str(err)},
            ) from err
        except OneMinAIError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": str(err)},
            ) from err

        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=text)
        )

        if not task.structure:
            return ai_task.GenDataTaskResult(
                conversation_id=chat_log.conversation_id, data=text
            )

        try:
            data = _parse_json(text)
        except json.JSONDecodeError as err:
            _LOGGER.error("Failed to parse JSON from 1min.ai: %s. Response: %s", err, text)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="json_parse_error"
            ) from err

        return ai_task.GenDataTaskResult(
            conversation_id=chat_log.conversation_id, data=data
        )

    async def _async_generate_image(
        self,
        task: ai_task.GenImageTask,
        chat_log: conversation.ChatLog,
    ) -> ai_task.GenImageTaskResult:
        """Handle a generate image task (async job on 1min.ai, then download)."""
        model = self._entry.options.get(CONF_IMAGE_MODEL, DEFAULT_IMAGE_MODEL)
        try:
            image = await self._client.generate_image(
                task.instructions,
                model,
                size=self._entry.options.get(CONF_IMAGE_SIZE, DEFAULT_IMAGE_SIZE),
                quality=self._entry.options.get(
                    CONF_IMAGE_QUALITY, DEFAULT_IMAGE_QUALITY
                ),
            )
        except OneMinAIAuthError as err:
            self._entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": str(err)},
            ) from err
        except OneMinAIError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": str(err)},
            ) from err

        return ai_task.GenImageTaskResult(
            image_data=image.data,
            conversation_id=chat_log.conversation_id,
            mime_type=image.mime_type,
            model=image.model,
        )
