from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

from homeassistant.components import conversation
from homeassistant.const import MATCH_ALL
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import intent
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OneMinAIConfigEntry
from .api import OneMinAIAuthError, OneMinAIClient, OneMinAIError
from .cache import TTLCache
from .const import (
    CONF_HISTORY_LIMIT,
    CONF_LOCAL_CONTROL,
    CONF_MAX_WORD,
    CONF_MODEL,
    CONF_NUM_OF_SITE,
    CONF_SYSTEM_PROMPT,
    CONF_WEB_SEARCH,
    CONVERSATION_CACHE_TTL,
    DEFAULT_HISTORY_LIMIT,
    DEFAULT_LOCAL_CONTROL,
    DEFAULT_MAX_WORD,
    DEFAULT_MODEL,
    DEFAULT_NUM_OF_SITE,
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_WEB_SEARCH,
    DOMAIN,
    MAX_CONVERSATION_CACHE,
    SUBENTRY_CONVERSATION,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class _RemoteConversation:
    """A 1min.ai conversation bound to one Assist conversation."""

    remote_id: str
    # (model, system prompt) it was created for: a change starts a new one.
    fingerprint: tuple[str, str]
    turns: int = 0  # answered turns, to know when to repeat the system prompt


def _conversation_cache(
    hass: HomeAssistant, subentry_id: str
) -> TTLCache[str, _RemoteConversation]:
    """Return the conversation cache of an agent.

    It lives in ``hass.data`` rather than on the entity: changing an option
    reloads the entry, and a chat in progress should survive that.
    """
    caches: dict[str, TTLCache[str, _RemoteConversation]] = hass.data.setdefault(
        DOMAIN, {}
    )
    if (cache := caches.get(subentry_id)) is None:
        cache = caches[subentry_id] = TTLCache(
            MAX_CONVERSATION_CACHE, CONVERSATION_CACHE_TTL, sliding=True
        )
    return cache


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OneMinAIConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one conversation entity per conversation subentry."""
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_CONVERSATION:
            continue
        async_add_entities(
            [OneMinAIConversationEntity(entry, subentry)],
            config_subentry_id=subentry.subentry_id,
        )


class OneMinAIConversationEntity(
    conversation.ConversationEntity, conversation.AbstractConversationAgent
):
    """1min.ai conversation agent entity with local home control."""

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, entry: OneMinAIConfigEntry, subentry: ConfigSubentry) -> None:
        """Initialize the agent."""
        self._entry = entry
        self._subentry = subentry
        self._client: OneMinAIClient = entry.runtime_data
        self._attr_unique_id = subentry.subentry_id
        self._attr_device_info = dr.DeviceInfo(
            identifiers={(DOMAIN, subentry.subentry_id)},
            name=subentry.title,
            manufacturer="1min.ai",
            model=subentry.data.get(CONF_MODEL, DEFAULT_MODEL),
            entry_type=dr.DeviceEntryType.SERVICE,
        )
        # Only advertise home control when local intents are really tried.
        if subentry.data.get(CONF_LOCAL_CONTROL, DEFAULT_LOCAL_CONTROL):
            self._attr_supported_features = (
                conversation.ConversationEntityFeature.CONTROL
            )
        # HA conversation_id -> 1min.ai conversation (set once hass is known).
        self._remote_conversations: TTLCache[str, _RemoteConversation]

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """The underlying LLMs are multilingual."""
        return MATCH_ALL

    async def async_added_to_hass(self) -> None:
        """Register the agent when added."""
        await super().async_added_to_hass()
        self._remote_conversations = _conversation_cache(
            self.hass, self._subentry.subentry_id
        )
        conversation.async_set_agent(self.hass, self._entry, self)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister the agent when removed."""
        conversation.async_unset_agent(self.hass, self._entry)
        await super().async_will_remove_from_hass()

    async def _async_handle_message(
        self,
        user_input: conversation.ConversationInput,
        chat_log: conversation.ChatLog,
    ) -> conversation.ConversationResult:
        """Process a sentence from Assist.

        Stratégie "local d'abord" :
        1. Si l'agent Assist natif reconnaît une intention, il l'exécute
           et sa réponse est renvoyée.
        2. Sinon, la phrase est envoyée à 1min.ai comme conversation libre.
        """
        if self._subentry.data.get(CONF_LOCAL_CONTROL, DEFAULT_LOCAL_CONTROL) and (
            local_result := await self._async_try_local_intents(user_input)
        ):
            return local_result

        return await self._async_process_llm(user_input, chat_log)

    async def _async_try_local_intents(
        self, user_input: conversation.ConversationInput
    ) -> conversation.ConversationResult | None:
        """Try to handle the sentence with the built-in Assist agent.

        Returns None when nothing matched (or when the default agent API is
        not available), so the caller falls back to the LLM.
        """
        agent = conversation.async_get_agent(self.hass)
        recognize = getattr(agent, "async_recognize_intents", None)
        if agent is None or recognize is None:
            _LOGGER.debug("Default agent unavailable, skipping local intents")
            return None

        try:
            # Recognise first: running the default agent on an unknown sentence
            # would write its "sorry, I didn't understand" reply to the chat log.
            if not await recognize(user_input):
                return None
            result = await agent.async_process(user_input)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Local intent processing failed (%s: %s), falling back to LLM",
                type(err).__name__,
                err,
            )
            return None

        response = result.response
        if (
            response.response_type == intent.IntentResponseType.ERROR
            and response.error_code == intent.IntentResponseErrorCode.NO_INTENT_MATCH
        ):
            return None

        _LOGGER.debug("Handled locally by Assist intents: %s", user_input.text)
        return result

    async def _async_process_llm(
        self,
        user_input: conversation.ConversationInput,
        chat_log: conversation.ChatLog,
    ) -> conversation.ConversationResult:
        """Send the sentence to 1min.ai."""
        options = self._subentry.data
        model = options.get(CONF_MODEL, DEFAULT_MODEL)
        system_prompt = options.get(CONF_SYSTEM_PROMPT, DEFAULT_SYSTEM_PROMPT)
        history_limit = int(options.get(CONF_HISTORY_LIMIT, DEFAULT_HISTORY_LIMIT))
        conversation_id = chat_log.conversation_id
        fingerprint = (model, system_prompt)

        intent_response = intent.IntentResponse(language=user_input.language)

        try:
            remote = self._remote_conversations.get(conversation_id)
            if remote is not None and remote.fingerprint != fingerprint:
                _LOGGER.debug("Model or prompt changed, new conversation")
                remote = None
            if remote is None:
                remote_id = await self._client.create_conversation(
                    f"Home Assistant {conversation_id[:8]}", model
                )
                _LOGGER.debug("Created new conversation: %s", conversation_id)
                # Only cache real remote conversations: if creation failed the
                # chat stays stateless and is retried on the next turn.
                if remote_id:
                    remote = _RemoteConversation(remote_id, fingerprint)
                    self._remote_conversations.set(conversation_id, remote)
            else:
                _LOGGER.debug("Reusing conversation: %s", conversation_id)

            # 1min.ai only replays the last `history_limit` messages, so the
            # system prompt must ride on the first turn, again before it slides
            # out of that window, and on every turn when there is no remote
            # history to carry it.
            prompt = user_input.text
            resend_every = max(1, history_limit // 2)
            if system_prompt and (remote is None or remote.turns % resend_every == 0):
                prompt = f"[System instructions: {system_prompt}]\n\n{prompt}"

            answer = await self._client.chat(
                prompt=prompt,
                model=model,
                conversation_id=remote.remote_id if remote else None,
                web_search=options.get(CONF_WEB_SEARCH, DEFAULT_WEB_SEARCH),
                num_of_site=int(options.get(CONF_NUM_OF_SITE, DEFAULT_NUM_OF_SITE)),
                max_word=int(options.get(CONF_MAX_WORD, DEFAULT_MAX_WORD)),
                history_limit=history_limit,
            )
            if remote is not None:
                remote.turns += 1
        except OneMinAIAuthError as err:
            _LOGGER.error("1min.ai rejected the API key: %s", err)
            self._entry.async_start_reauth(self.hass)
            return self._error_result(
                intent_response, conversation_id, f"Erreur 1min.ai : {err}"
            )
        except OneMinAIError as err:
            _LOGGER.error("1min.ai request failed: %s", err)
            return self._error_result(
                intent_response, conversation_id, f"Erreur 1min.ai : {err}"
            )

        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=answer)
        )
        return conversation.async_get_result_from_chat_log(user_input, chat_log)

    @staticmethod
    def _error_result(
        intent_response: intent.IntentResponse, conversation_id: str, message: str
    ) -> conversation.ConversationResult:
        intent_response.async_set_error(
            intent.IntentResponseErrorCode.UNKNOWN, message
        )
        return conversation.ConversationResult(
            response=intent_response, conversation_id=conversation_id
        )
