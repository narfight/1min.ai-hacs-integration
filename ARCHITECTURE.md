# Architecture

```
custom_components/oneminai/
├── __init__.py       # runtime_data (client), oneminai.ask service, v1 -> v2 migration
├── api.py            # async client for 1min.ai (chat-with-ai, conversations, assets upload, model/asset caches)
├── cache.py          # TTLCache: TTL + LRU, no HA import (unit-testable)
├── conversation.py   # Assist conversation entity (one per conversation subentry)
├── ai_task.py        # 3 AI Task entities: data (generate_data), image, decisions (evaluate)
├── evaluate.py       # evaluate prompt + answer parsing (no HA import, unit-testable)
├── config_flow.py    # setup, reauth, global options, one subentry flow per agent type
├── migration.py      # v1 options -> v2 subentries mapping (no HA import, unit-testable)
├── const.py          # constants and defaults
├── services.yaml     # service fields (texts live in translations)
├── strings.json      # English source strings
└── translations/     # en.json, fr.json
```

## Request flow

```
Assist -> OneMinAIConversationEntity._async_handle_message(user_input, chat_log)
  1. local_control on?
       conversation.async_get_agent(hass)  -> default Assist agent
       async_recognize_intents() empty     -> go to 2
       otherwise async_process()           -> return its result
       any failure / NO_INTENT_MATCH       -> go to 2
  2. _async_process_llm
       reuse or create the 1min.ai conversation for chat_log.conversation_id
         (cache in hass.data, sliding TTL 1 h, LRU max 100, survives an entry reload;
          a new (model, system prompt) starts a new remote conversation)
       prepend the system prompt on the first turn, every history_limit // 2 turns,
         and on every turn if there is no remote conversation
       OneMinAIClient.chat() -> answer
       chat_log.async_add_assistant_content_without_tools(answer)
```

## AI Task

`OneMinAITaskEntity._async_generate_data`: one stateless `chat()` call with the HA system prompt, the instructions and, if `task.structure` is set, its JSON schema (`probatio.to_openapi`, fallback `voluptuous_openapi.convert` before HA 2026.9). The answer is parsed (code fences and surrounding prose tolerated); invalid JSON raises `HomeAssistantError(json_parse_error)`.

### Image generation

`OneMinAIClient.generate_image`: `POST /api/features` (`IMAGE_GENERATOR`, `async: true`, `promptObject: {prompt, n, size, quality}` for `gpt-image-*` models, `{prompt}` otherwise) -> poll `GET /api/results/{uuid}` every 2 s (3 min max) until `SUCCESS`/`FAILURE` -> download `temporaryUrl` without the API key (pre-signed). MIME type comes from the response, else from the file extension.

## API client

`POST https://api.1min.ai/api/chat-with-ai` with header `API-KEY`. One `asyncio.timeout` (option `request_timeout`) covers request and body. No retry. 401/403 raise `OneMinAIAuthError`; other HTTP errors, timeouts, connection and JSON errors raise `OneMinAIError`.

## Caches

| What | Where | Key | Lifetime |
|------|-------|-----|----------|
| Chat / image model lists | `OneMinAIClient._catalogs` | `chat` / `image` | 1 h; last good copy served if the refresh fails (never on auth errors) |
| Uploaded assets | `OneMinAIClient._assets` | sha256(content) + mime + name | 1 h, max 32 |
| Remote conversations | `hass.data[DOMAIN][subentry_id]` | HA `conversation_id` | 1 h of inactivity (sliding), max 100 |
| AI Task answers | entity `_cache` (opt-in `cache_ttl`) | sha256(model, instructions or prompt, image keys, file ids) | `cache_ttl` s, max 64; stored only after a successful parse |

Image generation, `oneminai.ask` and conversations are never response-cached.

## Errors

| Error | Handling |
|-------|----------|
| `OneMinAIAuthError` (agent) | error response + reauth flow |
| `OneMinAIAuthError` (service) | `HomeAssistantError` + reauth flow |
| `OneMinAIError` | error response (agent) / `HomeAssistantError` (service) |
| local intent exception | warning, fallback to LLM |

## Model list

`OneMinAIClient.list_models`: `GET https://api.1min.ai/openai/v1/models` (`Authorization: Bearer`), IDs sorted. Used by the options flow to fill the chat model dropdown; any error falls back to `SUPPORTED_MODELS`. Image models have no listing endpoint.

## Service `oneminai.ask`

`prompt` (required), `model`, `web_search`, `images`, `conversation_id` (a 1min.ai conversation UUID). Returns `{"response": "..."}`. Uses the single loaded entry and its options (model, search settings, timeout).

## Adding an option

Add `CONF_*`/`DEFAULT_*` in `const.py`, the selector in `config_flow.py`, the label in `strings.json` + `translations/*.json`, and read it in `conversation.py`.
