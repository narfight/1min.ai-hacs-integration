"""AI Task platform for 1min.ai: one entity per specialisation.

Data (generate_data), Image (generate_image) and Decisions (evaluate) are
separate subentries, each with its own model and options.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from homeassistant.components import ai_task, conversation
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import llm
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OneMinAIConfigEntry
from .api import OneMinAIAuthError, OneMinAIClient, OneMinAIError
from .cache import TTLCache
from .const import (
    ATTACHMENT_MAX_BYTES,
    CONF_CACHE_TTL,
    CONF_IMAGE_MODEL,
    CONF_IMAGE_QUALITY,
    CONF_IMAGE_SIZE,
    CONF_MODEL,
    DEFAULT_CACHE_TTL,
    DEFAULT_IMAGE_MODEL,
    DEFAULT_IMAGE_QUALITY,
    DEFAULT_IMAGE_SIZE,
    DEFAULT_MODEL,
    DOMAIN,
    RESPONSE_CACHE_MAX,
    SUBENTRY_AI_TASK_DATA,
    SUBENTRY_AI_TASK_EVALUATE,
    SUBENTRY_AI_TASK_IMAGE,
)
from .evaluate import (
    EvaluationParseError,
    build_evaluation_prompt,
    parse_evaluation,
    parse_json,
)

_LOGGER = logging.getLogger(__name__)

# AITaskEntityFeature.EVALUATE only exists since Home Assistant 2026.11: stay
# loadable on older versions, where the Decisions option does not exist.
_EVALUATE_FEATURE = getattr(ai_task.AITaskEntityFeature, "EVALUATE", None)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OneMinAIConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one AI Task entity per AI Task subentry."""
    for subentry in entry.subentries.values():
        entity: OneMinAIBaseTaskEntity
        if subentry.subentry_type == SUBENTRY_AI_TASK_DATA:
            entity = OneMinAIDataEntity(entry, subentry)
        elif subentry.subentry_type == SUBENTRY_AI_TASK_IMAGE:
            entity = OneMinAIImageEntity(entry, subentry)
        elif subentry.subentry_type == SUBENTRY_AI_TASK_EVALUATE:
            if _EVALUATE_FEATURE is None:
                _LOGGER.warning(
                    "Decisions need Home Assistant 2026.11 or newer: %s is not added",
                    subentry.title,
                )
                continue
            entity = OneMinAIEvaluateEntity(entry, subentry)
        else:
            continue
        async_add_entities([entity], config_subentry_id=subentry.subentry_id)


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


def _read_attachment(path: Path) -> bytes:
    """Read an attachment from disk (blocking: run it in an executor)."""
    try:
        if path.stat().st_size > ATTACHMENT_MAX_BYTES:
            raise OneMinAIError(
                f"Attachment {path.name} is larger than "
                f"{ATTACHMENT_MAX_BYTES // (1024 * 1024)} MB"
            )
        return path.read_bytes()
    except OSError as err:
        raise OneMinAIError(f"Cannot read attachment {path.name}: {err}") from err


class OneMinAIBaseTaskEntity(ai_task.AITaskEntity):
    """Common part of the 1min.ai AI Task entities (one per subentry)."""

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, entry: OneMinAIConfigEntry, subentry: ConfigSubentry) -> None:
        """Initialize the entity."""
        self._entry = entry
        self._subentry = subentry
        self._client: OneMinAIClient = entry.runtime_data
        self._attr_unique_id = subentry.subentry_id
        self._attr_device_info = dr.DeviceInfo(
            identifiers={(DOMAIN, subentry.subentry_id)},
            name=subentry.title,
            manufacturer="1min.ai",
            model=subentry.data.get(CONF_MODEL) or subentry.data.get(CONF_IMAGE_MODEL),
            entry_type=dr.DeviceEntryType.SERVICE,
        )
        # Opt-in (cache_ttl > 0): an identical request is answered from memory.
        # Only answers that were parsed successfully are stored.
        ttl = float(subentry.data.get(CONF_CACHE_TTL, DEFAULT_CACHE_TTL))
        self._cache: TTLCache[str, str] | None = (
            TTLCache(RESPONSE_CACHE_MAX, ttl) if ttl > 0 else None
        )

    def _raise_api_error(self, err: OneMinAIError) -> None:
        """Map a 1min.ai error to a HomeAssistantError (starts reauth on 401/403)."""
        if isinstance(err, OneMinAIAuthError):
            self._entry.async_start_reauth(self.hass)
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="api_error",
            translation_placeholders={"error": str(err)},
        ) from err

    async def _async_upload(
        self, attachments: list[conversation.Attachment]
    ) -> tuple[list[str], list[str]]:
        """Upload the attachments in parallel: (image asset keys, other file ids).

        Images go to ``attachments.images`` (asset key), any other file to
        ``attachments.files`` (file id). The order of the attachments is kept.
        """

        async def upload(attachment: conversation.Attachment) -> tuple[bool, str]:
            data = await self.hass.async_add_executor_job(
                _read_attachment, attachment.path
            )
            asset = await self._client.upload_asset(
                data, attachment.path.name, attachment.mime_type
            )
            if attachment.mime_type.startswith("image/") and asset.key:
                return True, asset.key
            if asset.file_id:
                return False, asset.file_id
            raise OneMinAIError(
                f"1min.ai did not return a usable id for {attachment.path.name}"
            )

        results = await asyncio.gather(
            *(upload(attachment) for attachment in attachments),
            return_exceptions=True,
        )
        images: list[str] = []
        files: list[str] = []
        for result in results:
            if isinstance(result, BaseException):
                raise result
            (images if result[0] else files).append(result[1])
        return images, files

    async def _async_chat(
        self,
        prompt: str,
        attachments: list[conversation.Attachment] | None = None,
        parse: Callable[[str], Any] | None = None,
        cache_seed: str | None = None,
    ) -> tuple[str, Any]:
        """Send one stateless chat request: returns ``(text, parse(text))``.

        ``parse`` turns the answer into the final result and raises a
        HomeAssistantError when it is unusable: such an answer is never cached.
        ``cache_seed`` replaces the prompt in the cache key (used to leave out
        parts that change on every call, like the Home Assistant system prompt).
        API errors are mapped to HA errors.
        """
        parse = parse or (lambda text: text)
        model = self._subentry.data.get(CONF_MODEL, DEFAULT_MODEL)
        key: str | None = None
        try:
            images, files = await self._async_upload(attachments or [])
            if self._cache is not None:
                key = hashlib.sha256(
                    json.dumps(
                        [model, cache_seed or prompt, images, files],
                        ensure_ascii=False,
                    ).encode()
                ).hexdigest()
                if (cached := self._cache.get(key)) is not None:
                    _LOGGER.debug("%s: answered from the response cache", self.entity_id)
                    return cached, parse(cached)
            text = await self._client.chat(
                prompt=prompt,
                model=model,
                images=images or None,
                files=files or None,
            )
        except OneMinAIError as err:
            self._raise_api_error(err)
            raise  # pragma: no cover (_raise_api_error always raises)

        parsed = parse(text)
        if self._cache is not None and key is not None:
            self._cache.set(key, text)
        return text, parsed


class OneMinAIDataEntity(OneMinAIBaseTaskEntity):
    """AI Task "Data": ai_task.generate_data (text or structured), with attachments.

    1min.ai has no native structured output: the JSON schema is put in the
    prompt and the answer is parsed.
    """

    _attr_supported_features = (
        ai_task.AITaskEntityFeature.GENERATE_DATA
        | ai_task.AITaskEntityFeature.SUPPORT_ATTACHMENTS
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
        # What identifies the request: the HA system prompt is left out of the
        # response cache key since it carries the current time.
        seed_parts: list[str] = [task.instructions]
        parts.append(task.instructions)
        if task.structure:
            schema = _structure_to_json_schema(task.structure, chat_log)
            schema_prompt = (
                "Reply with ONLY a JSON object that matches this JSON schema. "
                "No markdown, no code fence, no text before or after.\n"
                f"{json.dumps(schema, ensure_ascii=False)}"
            )
            parts.append(schema_prompt)
            seed_parts.append(schema_prompt)

        def parse(text: str) -> Any:
            if not task.structure:
                return text
            try:
                return parse_json(text)
            except json.JSONDecodeError as err:
                _LOGGER.error(
                    "Failed to parse JSON from 1min.ai: %s. Response: %s", err, text
                )
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="json_parse_error"
                ) from err

        text, data = await self._async_chat(
            "\n\n".join(parts),
            task.attachments,
            parse=parse,
            cache_seed="\n\n".join(seed_parts),
        )

        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=text)
        )

        return ai_task.GenDataTaskResult(
            conversation_id=chat_log.conversation_id, data=data
        )


class OneMinAIImageEntity(OneMinAIBaseTaskEntity):
    """AI Task "Image": ai_task.generate_image (async job on 1min.ai)."""

    _attr_supported_features = ai_task.AITaskEntityFeature.GENERATE_IMAGE

    async def _async_generate_image(
        self,
        task: ai_task.GenImageTask,
        chat_log: conversation.ChatLog,
    ) -> ai_task.GenImageTaskResult:
        """Handle a generate image task (async job on 1min.ai, then download)."""
        model = self._subentry.data.get(CONF_IMAGE_MODEL, DEFAULT_IMAGE_MODEL)
        try:
            image = await self._client.generate_image(
                task.instructions,
                model,
                size=self._subentry.data.get(CONF_IMAGE_SIZE, DEFAULT_IMAGE_SIZE),
                quality=self._subentry.data.get(
                    CONF_IMAGE_QUALITY, DEFAULT_IMAGE_QUALITY
                ),
            )
        except OneMinAIError as err:
            self._raise_api_error(err)
            raise  # pragma: no cover

        return ai_task.GenImageTaskResult(
            image_data=image.data,
            conversation_id=chat_log.conversation_id,
            mime_type=image.mime_type,
            model=image.model,
        )


class OneMinAIEvaluateEntity(OneMinAIBaseTaskEntity):
    """AI Task "Decisions": ai_task.evaluate (noul / choice / score questions).

    The probabilities are stated by the model, not token likelihoods.
    """

    _attr_supported_features = (
        (_EVALUATE_FEATURE or ai_task.AITaskEntityFeature(0))
        | ai_task.AITaskEntityFeature.SUPPORT_ATTACHMENTS
    )

    async def _async_evaluate(
        self, task: ai_task.EvaluationTask
    ) -> ai_task.EvaluationTaskResult:
        """Handle an evaluation task (Decisions): one stateless request."""

        def parse(text: str) -> dict[str, dict[str, Any]]:
            try:
                return parse_evaluation(text, task.questions)
            except EvaluationParseError as err:
                _LOGGER.error(
                    "Invalid evaluation answer from 1min.ai: %s. Response: %s", err, text
                )
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="evaluate_invalid_answer",
                    translation_placeholders={"error": str(err)},
                ) from err

        _, parsed = await self._async_chat(
            build_evaluation_prompt(
                task.name,
                task.state,
                task.questions,
                has_attachments=bool(task.attachments),
            ),
            task.attachments,
            parse=parse,
        )

        answers: dict[str, ai_task.EvaluationAnswer] = {}
        for qid, answer in parsed.items():
            if answer["type"] == "noul":
                answers[qid] = ai_task.NoulAnswer(noul=answer["noul"])
            elif answer["type"] == "choice":
                answers[qid] = ai_task.ChoiceAnswer(
                    choice=answer["choice"], probabilities=answer["probabilities"]
                )
            else:
                answers[qid] = ai_task.ScoreAnswer(
                    score=answer["score"], probabilities=answer["probabilities"]
                )
        return ai_task.EvaluationTaskResult(answers=answers)
