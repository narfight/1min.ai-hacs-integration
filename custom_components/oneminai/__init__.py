from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import OneMinAIAuthError, OneMinAIClient, OneMinAIError
from .const import (
    ATTR_CONVERSATION_ID,
    ATTR_IMAGES,
    ATTR_MODEL,
    ATTR_PROMPT,
    ATTR_WEB_SEARCH,
    CONF_API_KEY,
    CONF_MAX_WORD,
    CONF_MODEL,
    CONF_NUM_OF_SITE,
    CONF_REQUEST_TIMEOUT,
    DEFAULT_MAX_WORD,
    DEFAULT_MODEL,
    DEFAULT_NUM_OF_SITE,
    DEFAULT_REQUEST_TIMEOUT,
    DOMAIN,
    SERVICE_ASK,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.AI_TASK, Platform.CONVERSATION]

type OneMinAIConfigEntry = ConfigEntry[OneMinAIClient]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_ASK_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_PROMPT): cv.string,
        vol.Optional(ATTR_MODEL): cv.string,
        vol.Optional(ATTR_WEB_SEARCH, default=False): cv.boolean,
        vol.Optional(ATTR_IMAGES): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_CONVERSATION_ID): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the oneminai.ask service once, independent of config entries."""

    async def handle_ask(call: ServiceCall) -> ServiceResponse:
        entries: list[OneMinAIConfigEntry] = hass.config_entries.async_loaded_entries(
            DOMAIN
        )
        if not entries:
            raise ServiceValidationError("1min.ai is not set up or not loaded")
        entry = entries[0]
        options = entry.options

        try:
            answer = await entry.runtime_data.chat(
                prompt=call.data[ATTR_PROMPT],
                model=call.data.get(
                    ATTR_MODEL, options.get(CONF_MODEL, DEFAULT_MODEL)
                ),
                web_search=call.data[ATTR_WEB_SEARCH],
                num_of_site=int(options.get(CONF_NUM_OF_SITE, DEFAULT_NUM_OF_SITE)),
                max_word=int(options.get(CONF_MAX_WORD, DEFAULT_MAX_WORD)),
                images=call.data.get(ATTR_IMAGES),
                conversation_id=call.data.get(ATTR_CONVERSATION_ID),
            )
        except OneMinAIAuthError as err:
            entry.async_start_reauth(hass)
            raise HomeAssistantError(f"1min.ai authentication error: {err}") from err
        except OneMinAIError as err:
            raise HomeAssistantError(f"1min.ai error: {err}") from err
        return {"response": answer}

    hass.services.async_register(
        DOMAIN,
        SERVICE_ASK,
        handle_ask,
        schema=SERVICE_ASK_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: OneMinAIConfigEntry) -> bool:
    """Set up 1min.ai from a config entry.

    No request is sent here: a real chat call costs credits and would
    run on every restart / options change. An invalid key is detected on
    first use and triggers the reauth flow.
    """
    entry.runtime_data = OneMinAIClient(
        async_get_clientsession(hass),
        entry.data[CONF_API_KEY],
        timeout=float(entry.options.get(CONF_REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT)),
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OneMinAIConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(
    hass: HomeAssistant, entry: OneMinAIConfigEntry
) -> None:
    """Reload entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
