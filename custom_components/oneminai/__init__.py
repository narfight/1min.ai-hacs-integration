from __future__ import annotations

import logging
from types import MappingProxyType

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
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
    SUBENTRY_AI_TASK_DATA,
    SUBENTRY_CONVERSATION,
)
from .migration import global_options, legacy_subentries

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
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="ask_not_loaded"
            )
        entry = entries[0]
        # Defaults of the service: the first conversation agent of the entry.
        options = next(
            (
                sub.data
                for sub in entry.subentries.values()
                if sub.subentry_type == SUBENTRY_CONVERSATION
            ),
            {},
        )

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
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="ask_auth_error",
                translation_placeholders={"error": str(err)},
            ) from err
        except OneMinAIError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"error": str(err)},
            ) from err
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


async def async_migrate_entry(hass: HomeAssistant, entry: OneMinAIConfigEntry) -> bool:
    """Migrate a config entry.

    v1 -> v2: the single set of options becomes one subentry per
    specialisation (conversation, AI Task data / image / decisions), each with
    its own options. Only the request timeout stays on the entry.
    """
    if entry.version > 2:
        return False  # created by a newer version: downgrade is not supported

    if entry.version == 1:
        _LOGGER.debug("Migrating 1min.ai config entry from version 1 to 2")
        created: dict[str, ConfigSubentry] = {}
        for subentry_type, title, data in legacy_subentries(entry.options, entry.title):
            subentry = ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=subentry_type,
                title=title,
                unique_id=None,
            )
            hass.config_entries.async_add_subentry(entry, subentry)
            created[subentry_type] = subentry

        try:
            _migrate_registries(hass, entry, created)
        except Exception:  # noqa: BLE001
            # Never block the migration: worst case, new entity ids are created.
            _LOGGER.exception("Could not move the existing entities to subentries")

        hass.config_entries.async_update_entry(
            entry, options=global_options(entry.options), version=2, minor_version=1
        )
    return True


def _migrate_registries(
    hass: HomeAssistant,
    entry: OneMinAIConfigEntry,
    created: dict[str, ConfigSubentry],
) -> None:
    """Re-attach the v1 entities (and their entity ids) to the new subentries."""
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    conversation_sub = created[SUBENTRY_CONVERSATION]
    data_sub = created[SUBENTRY_AI_TASK_DATA]

    # The conversation entity keeps the existing device.
    if entity_id := entity_registry.async_get_entity_id(
        "conversation", DOMAIN, entry.entry_id
    ):
        entity_registry.async_update_entity(
            entity_id,
            config_entry_id=entry.entry_id,
            config_subentry_id=conversation_sub.subentry_id,
            new_unique_id=conversation_sub.subentry_id,
        )
    if device := device_registry.async_get_device(
        identifiers={(DOMAIN, entry.entry_id)}
    ):
        device_registry.async_update_device(
            device.id,
            new_identifiers={(DOMAIN, conversation_sub.subentry_id)},
            new_config_entry_id=entry.entry_id,
            new_config_subentry_id=conversation_sub.subentry_id,
        )

    # The v1 AI Task entity becomes the "Data" one (its entity id and the
    # preferred-entity setting keep working); it is re-linked to the new
    # device of that subentry when the platform adds it.
    if entity_id := entity_registry.async_get_entity_id(
        "ai_task", DOMAIN, f"{entry.entry_id}_ai_task"
    ):
        entity_registry.async_update_entity(
            entity_id,
            config_entry_id=entry.entry_id,
            config_subentry_id=data_sub.subentry_id,
            new_unique_id=data_sub.subentry_id,
            device_id=None,
        )
