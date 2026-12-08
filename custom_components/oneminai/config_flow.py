from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import OneMinAIAuthError, OneMinAIClient, OneMinAIError
from .const import (
    CONF_API_KEY,
    CONF_CACHE_TTL,
    CONF_HISTORY_LIMIT,
    CONF_IMAGE_MODEL,
    CONF_IMAGE_QUALITY,
    CONF_IMAGE_SIZE,
    CONF_LOCAL_CONTROL,
    CONF_MAX_WORD,
    CONF_MODEL,
    CONF_NUM_OF_SITE,
    CONF_REQUEST_TIMEOUT,
    CONF_SYSTEM_PROMPT,
    CONF_WEB_SEARCH,
    DEFAULT_CACHE_TTL,
    DEFAULT_HISTORY_LIMIT,
    DEFAULT_IMAGE_MODEL,
    DEFAULT_IMAGE_QUALITY,
    DEFAULT_IMAGE_SIZE,
    DEFAULT_LOCAL_CONTROL,
    DEFAULT_MAX_WORD,
    DEFAULT_MODEL,
    DEFAULT_NUM_OF_SITE,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_SUBENTRY_OPTIONS,
    DEFAULT_SUBENTRY_TITLES,
    DEFAULT_WEB_SEARCH,
    DOMAIN,
    IMAGE_MODEL_LABELS,
    SUBENTRY_AI_TASK_DATA,
    SUBENTRY_AI_TASK_EVALUATE,
    SUBENTRY_AI_TASK_IMAGE,
    SUBENTRY_CONVERSATION,
    SUPPORTED_IMAGE_QUALITIES,
    SUPPORTED_IMAGE_SIZES,
    SUPPORTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class OneMinAIConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for 1min.ai."""

    VERSION = 2
    MINOR_VERSION = 1

    async def _async_validate_key(self, api_key: str) -> dict[str, str]:
        """Return config flow errors for this API key (empty when valid)."""
        client = OneMinAIClient(async_get_clientsession(self.hass), api_key)
        try:
            await client.validate(DEFAULT_MODEL)
        except OneMinAIAuthError:
            return {"base": "invalid_auth"}
        except OneMinAIError:
            return {"base": "cannot_connect"}
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected exception")
            return {"base": "unknown"}
        return {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate_key(user_input[CONF_API_KEY])
            if not errors:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="1min.ai",
                    data=user_input,
                    options={CONF_REQUEST_TIMEOUT: DEFAULT_REQUEST_TIMEOUT},
                    subentries=[
                        {
                            "subentry_type": subentry_type,
                            "data": dict(DEFAULT_SUBENTRY_OPTIONS[subentry_type]),
                            "title": DEFAULT_SUBENTRY_TITLES[subentry_type],
                            "unique_id": None,
                        }
                        for subentry_type in SUBENTRY_FLOWS
                    ],
                )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauth when 1min.ai rejects the stored API key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate_key(user_input[CONF_API_KEY])
            if not errors:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(),
                    data_updates={CONF_API_KEY: user_input[CONF_API_KEY]},
                )

        return self.async_show_form(
            step_id="reauth_confirm", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the subentries (specialised identities) that can be added."""
        return SUBENTRY_FLOWS

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return OneMinAIOptionsFlow()


class OneMinAIOptionsFlow(OptionsFlow):
    """Global options: only what applies to the API client itself.

    Model, prompt, image options, ... live in each subentry (agent).
    """

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        timeout = self.config_entry.options.get(
            CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_REQUEST_TIMEOUT, default=timeout): NumberSelector(
                    NumberSelectorConfig(
                        min=10, max=120, step=10, mode=NumberSelectorMode.BOX
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)


async def _async_chat_models(client: OneMinAIClient, current: str | None) -> list[str]:
    """Chat models from the 1min.ai API, or the built-in list if unavailable."""
    try:
        models = await client.list_models()
    except OneMinAIError as err:
        _LOGGER.debug("Could not fetch the 1min.ai model list: %s", err)
        models = []
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Unexpected error while fetching the model list")
        models = []
    models = models or list(SUPPORTED_MODELS)
    if current and current not in models:
        models.insert(0, current)
    return models


async def _async_image_models(
    client: OneMinAIClient, current: str | None
) -> dict[str, str]:
    """Image models from 1min.ai, or the built-in list if unavailable."""
    try:
        models = await client.list_image_models()
    except OneMinAIError as err:
        _LOGGER.debug("Could not fetch the 1min.ai image model list: %s", err)
        models = dict(IMAGE_MODEL_LABELS)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Unexpected error while fetching the image model list")
        models = dict(IMAGE_MODEL_LABELS)
    if current and current not in models:
        models = {current: IMAGE_MODEL_LABELS.get(current, current), **models}
    return models


class OneMinAISubentryFlow(ConfigSubentryFlow):
    """Add or reconfigure one agent (subentry). Subclasses give the fields."""

    subentry_type: str
    options: dict[str, Any]

    @property
    def _is_new(self) -> bool:
        return self.source == "user"

    async def _async_fields(self, options: Mapping[str, Any]) -> dict[Any, Any]:
        """Return the schema fields of this agent type."""
        raise NotImplementedError

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add an agent."""
        self.options = dict(DEFAULT_SUBENTRY_OPTIONS[self.subentry_type])
        return await self.async_step_init()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Reconfigure an agent."""
        self.options = dict(self._get_reconfigure_subentry().data)
        return await self.async_step_init()

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Show the options of the agent and save them."""
        if self._get_entry().state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="entry_not_loaded")

        if user_input is not None:
            self.options.update(user_input)
            if self._is_new:
                return self.async_create_entry(
                    title=self.options.pop(CONF_NAME), data=self.options
                )
            return self.async_update_and_abort(
                self._get_entry(),
                self._get_reconfigure_subentry(),
                data=self.options,
            )

        fields: dict[Any, Any] = {}
        if self._is_new:
            fields[
                vol.Required(
                    CONF_NAME, default=DEFAULT_SUBENTRY_TITLES[self.subentry_type]
                )
            ] = str
        fields.update(await self._async_fields(self.options))
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))

    def _model_field(self, models: list[str], options: Mapping[str, Any]) -> dict:
        return {
            vol.Required(
                CONF_MODEL, default=options.get(CONF_MODEL, DEFAULT_MODEL)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=models,
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        }


class OneMinAIModelSubentryFlow(OneMinAISubentryFlow):
    """Agents that only need a chat model (AI Task data and decisions)."""

    async def _async_fields(self, options: Mapping[str, Any]) -> dict[Any, Any]:
        client: OneMinAIClient = self._get_entry().runtime_data
        models = await _async_chat_models(client, options.get(CONF_MODEL))
        return self._model_field(models, options)


class OneMinAITaskSubentryFlow(OneMinAIModelSubentryFlow):
    """Stateless text AI Tasks: a model plus the optional response cache."""

    async def _async_fields(self, options: Mapping[str, Any]) -> dict[Any, Any]:
        fields = await super()._async_fields(options)
        fields[
            vol.Required(
                CONF_CACHE_TTL, default=options.get(CONF_CACHE_TTL, DEFAULT_CACHE_TTL)
            )
        ] = NumberSelector(
            NumberSelectorConfig(
                min=0,
                max=86400,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="s",
            )
        )
        return fields


class OneMinAIDataSubentryFlow(OneMinAITaskSubentryFlow):
    """AI Task: generate_data."""

    subentry_type = SUBENTRY_AI_TASK_DATA


class OneMinAIEvaluateSubentryFlow(OneMinAITaskSubentryFlow):
    """AI Task: evaluate (Decisions)."""

    subentry_type = SUBENTRY_AI_TASK_EVALUATE


class OneMinAIImageSubentryFlow(OneMinAISubentryFlow):
    """AI Task: generate_image. No chat option here, only image ones."""

    subentry_type = SUBENTRY_AI_TASK_IMAGE

    async def _async_fields(self, options: Mapping[str, Any]) -> dict[Any, Any]:
        client: OneMinAIClient = self._get_entry().runtime_data
        image_models = await _async_image_models(client, options.get(CONF_IMAGE_MODEL))
        return {
            vol.Required(
                CONF_IMAGE_MODEL,
                default=options.get(CONF_IMAGE_MODEL, DEFAULT_IMAGE_MODEL),
            ): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=model, label=label)
                        for model, label in image_models.items()
                    ],
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_IMAGE_SIZE,
                default=options.get(CONF_IMAGE_SIZE, DEFAULT_IMAGE_SIZE),
            ): SelectSelector(
                SelectSelectorConfig(
                    options=SUPPORTED_IMAGE_SIZES, mode=SelectSelectorMode.DROPDOWN
                )
            ),
            vol.Required(
                CONF_IMAGE_QUALITY,
                default=options.get(CONF_IMAGE_QUALITY, DEFAULT_IMAGE_QUALITY),
            ): SelectSelector(
                SelectSelectorConfig(
                    options=SUPPORTED_IMAGE_QUALITIES, mode=SelectSelectorMode.DROPDOWN
                )
            ),
        }


class OneMinAIConversationSubentryFlow(OneMinAIModelSubentryFlow):
    """Assist conversation agent: model, prompt, web search, history."""

    subentry_type = SUBENTRY_CONVERSATION

    async def _async_fields(self, options: Mapping[str, Any]) -> dict[Any, Any]:
        fields = await super()._async_fields(options)
        fields.update(
            {
                vol.Required(
                    CONF_SYSTEM_PROMPT,
                    default=options.get(CONF_SYSTEM_PROMPT, DEFAULT_SYSTEM_PROMPT),
                ): TextSelector(TextSelectorConfig(multiline=True)),
                vol.Required(
                    CONF_LOCAL_CONTROL,
                    default=options.get(CONF_LOCAL_CONTROL, DEFAULT_LOCAL_CONTROL),
                ): BooleanSelector(),
                vol.Required(
                    CONF_WEB_SEARCH,
                    default=options.get(CONF_WEB_SEARCH, DEFAULT_WEB_SEARCH),
                ): BooleanSelector(),
                vol.Required(
                    CONF_NUM_OF_SITE,
                    default=options.get(CONF_NUM_OF_SITE, DEFAULT_NUM_OF_SITE),
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=10, mode=NumberSelectorMode.SLIDER)
                ),
                vol.Required(
                    CONF_MAX_WORD,
                    default=options.get(CONF_MAX_WORD, DEFAULT_MAX_WORD),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=100, max=5000, step=100, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_HISTORY_LIMIT,
                    default=options.get(CONF_HISTORY_LIMIT, DEFAULT_HISTORY_LIMIT),
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=50, mode=NumberSelectorMode.SLIDER)
                ),
            }
        )
        return fields


SUBENTRY_FLOWS: dict[str, type[ConfigSubentryFlow]] = {
    SUBENTRY_CONVERSATION: OneMinAIConversationSubentryFlow,
    SUBENTRY_AI_TASK_DATA: OneMinAIDataSubentryFlow,
    SUBENTRY_AI_TASK_IMAGE: OneMinAIImageSubentryFlow,
    SUBENTRY_AI_TASK_EVALUATE: OneMinAIEvaluateSubentryFlow,
}
