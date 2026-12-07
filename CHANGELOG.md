# Changelog

## [1.4.1]

### Fixed
- `ai_task.generate_image` failed with `HTTP 400 MISSING_REQUIRED_FIELDS` on `gpt-image-1` (and would on `gpt-image-2`): `size` and `quality` are required by the API even though the docs list them as optional for some models. They are now always sent for `gpt-image-*` models.

### Added
- New options **Image size** (`1024x1024`, `1536x1024`, `1024x1536`) and **Image quality** (`low`, `medium`, `high`), used by `ai_task.generate_image`. Defaults: `1024x1024`, `medium`.

## [1.4.0]

### Added
- `ai_task.generate_image`: asynchronous `IMAGE_GENERATOR` job on 1min.ai, polled through the Get Result API, image downloaded from its signed URL. New option **Image model** (default `gpt-image-1-mini`).
- 1min.ai error messages (`error.code: message`) are shown instead of the raw body.

### Fixed
- Creating a remote conversation did not send the required `model`, so the request could be rejected and chats stayed stateless.

### Changed
- Model list refreshed with IDs quoted in the 1min.ai docs (removed `claude-3-*` and `gemini-1.5-*`, which are not documented). Any ID can still be typed.

## [1.3.0]

### Added
- AI Task platform: `ai_task.generate_data` (text and structured data, **Suggest** button). Structured output is obtained by putting the JSON schema in the prompt and parsing the answer. No attachments, image generation or evaluation.

## [1.2.0]

### Fixed
- Local-first was silently broken on recent Home Assistant (`default_agent.async_get_default_agent` no longer exists): every sentence went to the LLM. The default agent is now obtained with `conversation.async_get_agent`.
- The "Request timeout" option was never applied (a constant was used). It is now passed to the API client and covers the response body too.
- API response is read inside the `async with` block (connection was never released on errors).
- Failed remote conversation creation cached `None`, so the system prompt was lost after the first message. Such conversations are no longer cached and the prompt is resent.
- Conversation cache evicts least recently used entries until it is under the limit (was a single eviction) and uses a monotonic clock.
- `oneminai.ask` is registered once in `async_setup` and always uses the loaded entry (was bound to the last entry set up and removed on unload).
- `manifest.json`: removed the invalid `homeassistant` key (minimum version lives in `hacs.json`).
- Added `translations/en.json` (custom integrations do not load `strings.json`) and moved service texts to translations.

### Changed
- No chat request at startup/reload anymore (it consumed credits and delayed setup). An invalid key is detected on first use and starts re-authentication.
- Added re-authentication flow.
- Conversation entity uses the chat log (`_async_handle_message`), so turns appear in Assist debug and traces; device registry entry added.
- `CONTROL` feature only advertised when local control is enabled.
- `entry.runtime_data` instead of `hass.data`; `asyncio.timeout` instead of `async_timeout`.
- Minimum Home Assistant: 2025.8.

### Removed
- `requirements.txt`, `MODIFICATIONS.md`, duplicate `custom_components/icon.png`.

## [1.1.0] - 2025-01-15

### Added
- Conversation cache with TTL (1 h) and size limit (100)
- Better debug logging
- Configurable timeout option (not wired until 1.2.0)
- README, HACS support

### Changed
- More precise exception handling
- HACS-compliant manifest

### Fixed
- Memory leak on `_remote_conversations`

## [1.0.0]

### Initial release
- 1min.ai conversation agent for Home Assistant with local-first intents
- Multi-model support, optional web search, conversation history, image prompts
