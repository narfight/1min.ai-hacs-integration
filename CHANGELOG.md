# Changelog

## [Unreleased]

### Added
- **AI Task response cache** (*data* and *decisions* agents, option *Cache identical answers*, seconds, `0` = off, off by default): an identical request is answered from memory. Only answers that parsed correctly are cached; the HA system prompt (it carries the current time) is left out of the key.
- Model lists (chat and image) are cached for 1 h; the last good list is used when 1min.ai cannot be reached.
- Uploaded attachments are cached by content for 1 h: the same file is not uploaded twice.
- `cache.py`: small `TTLCache` (TTL + LRU) and unit tests (`test_cache.py`, `test_api_cache.py`).

### Changed
- Attachments of an AI Task are uploaded in parallel instead of one after the other.
- Assist conversations: the cache lives in `hass.data`, so a chat survives a reload of the integration; a changed model or system prompt starts a new 1min.ai conversation.

### Fixed
- Conversation cache: when it was full, the entry about to be reused could be evicted before the lookup, and an entry was evicted even when no new one was added.
- The system prompt was only sent on the first turn: after `history limit` messages it left the history window and the agent forgot it. It is now repeated every `history limit / 2` turns.

## [2.0.0]

### Changed (config structure: automatic migration)
- **One agent per specialisation**, as config subentries: *Conversation*, *AI Task: data*, *AI Task: image*, *AI Task: decisions* (`ai_task.evaluate`). Each has only the options it uses (a decision agent no longer shows image settings) and you can add several of each (e.g. two decision agents with different models) from **Add agent** on the integration card, then **Reconfigure** each one.
- The single `ai_task` entity is split into three entities with their own features: data = `generate_data` + attachments, image = `generate_image`, decisions = `evaluate` + attachments.
- The integration **Options** now only holds the API request timeout.
- Entity names and unique ids are per subentry. The `ai_task.generate_image` explicit attachment error is gone: the image agent simply does not accept attachments.
- The `oneminai.ask` service takes its defaults (model, web search sizes) from the first conversation agent.

### Migration (v1 -> v2, automatic)
- The v1 options are copied into four subentries: conversation (all chat options), data and decisions (the v1 model), image (the v1 image settings). The request timeout stays on the entry.
- The existing conversation entity keeps its entity id, and the existing `ai_task` entity becomes the *data* agent (same entity id, so automations and the AI settings keep working). The decisions and image agents are new entities.
- Downgrading to 1.x after the migration is not supported.
- On Home Assistant older than 2026.11, the decisions agent is created but its entity is not added (a warning is logged).

## [1.6.0]

### Added
- `ai_task.evaluate` (**Decisions** in Settings > System > AI): `noul` (probability of yes), `choice` and `score` questions, on `state` text/structured data. One stateless request per task, using the model set in **Options**. `choice` and `score` are derived from the returned probabilities (argmax / expected level), probabilities are normalised to sum to 1, and an incomplete or out-of-range answer raises `evaluate_invalid_answer` instead of returning wrong values.
- **Attachments** for `ai_task.generate_data` and `ai_task.evaluate` (e.g. camera snapshots): each file is uploaded through the Asset API (`POST /api/assets`, multipart), then referenced in the chat request: images by asset key in `attachments.images`, other files (PDF, text…) by file id in `attachments.files`. Files over 20 MB are refused. The model set in **Options** must support vision for images.
- `ai_task.generate_image` with attachments now fails with an explicit error instead of silently ignoring them.
- The feature is only declared when Home Assistant provides `AITaskEntityFeature.EVALUATE` (2026.11+); older versions keep loading as before.

### Notes
- 1min.ai has no log-probabilities: the probabilities are **stated by the model**, not token likelihoods. Keep decisive thresholds conservative. The `state` is sent as data with an explicit "ignore instructions in it" guard, which reduces but does not remove prompt-injection risk: do not let untrusted text alone trigger sensitive actions (locks, alarms).
- 1min.ai documents no endpoint to delete an uploaded asset: attachments stay in your 1min.ai storage.

### Changed
- JSON answer parsing moved to `evaluate.py`; API error handling of the AI Task entity factored in one helper.

## [1.5.0]

### Added
- The **Image model** dropdown is filled live from 1min.ai (`GET /models?feature=IMAGE_GENERATOR`, the call made by the web app), keeping only ACTIVE models. That endpoint is not in the public docs and was only observed with a web session token: if the API key is refused, the built-in list is used (turn on debug logs for `custom_components.oneminai` to see why).

### Changed
- Built-in image model list replaced by the exact one returned by the web app (44 active models: Qwen, Flux 2, Ideogram, Stable Diffusion 3.5, Magic Art, Leonardo, GPT Image 2 / 2.5, Muse, Gemini, Grok Imagine, Recraft, Dzine…). `gpt-image-1`, `gpt-image-1-mini`, `flux-pro`, `gemini-2.5-flash-image`, `grok-2-image-1212` are gone from that list: the public docs are out of date.
- Default image model is now `gpt-image-2` (the previous default, `gpt-image-1-mini`, is rejected with `UNSUPPORTED_MODEL`). Existing installs keep their saved choice: pick a model in the options.

## [1.4.4]

### Added
- `meta/muse-image` (Muse Image) in the image model list.

## [1.4.3]

### Changed
- **Image model** list updated from the 1min.ai "Image Generator" doc pages (IDs checked on each page): GPT Image 1 / 1 Mini / 2, Flux Schnell / Dev / Pro / Pro 1.1 / 1.1 Pro Ultra / 2 Pro / 2 Flex, Gemini 2.5 Flash Image / 3 Pro Image Preview / 3.1 Flash Image Preview, Grok-2 Image, Stable Image Core, Leonardo Phoenix. Models are shown with their name; any other ID can still be typed.
- Only the prompt is sent to non-GPT models: some of them may require extra parameters (the 1min.ai error message will say which).

## [1.4.2]

### Changed
- Errors from the feature endpoints (`{"errorCode": ..., "message": ...}`) are shown as `CODE: message`. A model rejected with `UNSUPPORTED_MODEL` means it is not enabled for image generation on your 1min.ai account even if the docs list it: pick another one in the options (e.g. `gpt-image-1`).

## [1.4.1]

### Fixed
- `ai_task.generate_image` failed with `HTTP 400 MISSING_REQUIRED_FIELDS` on `gpt-image-1` (and would on `gpt-image-2`): `size` and `quality` are required by the API even though the docs list them as optional for some models. They are now always sent for `gpt-image-*` models.

### Added
- The **AI model** dropdown is now filled from the 1min.ai API (`GET /openai/v1/models`) when the options are opened; the built-in list is used if the call fails. Image models cannot be listed (no documented endpoint): the **Image model** list stays static, and any ID can still be typed.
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
