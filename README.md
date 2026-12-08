*Please :star: this repo if you find it useful*

# 1min.ai for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Default-orange.svg)](https://github.com/hacs/integration)

Replace Home Assistant's default conversation agent with a powerful AI-driven assistant powered by [1min.ai](https://1min.ai). Supports multi-model switching (GPT-4, Claude, Gemini, Mistral, etc.), web search, and conversational history.

# How it works

The integration acts as your Home Assistant conversation agent and follows this flow:

1. **User sends a prompt** via Assist (voice or text)
2. **Local intent matching** - Attempts to handle home automation commands locally (lights, switches, covers, etc.)
3. **If no local match** → Sends request to 1min.ai API with conversational context
4. **Response** returned to user

This "local-first" strategy keeps simple commands fast and instant, while complex queries leverage AI models for intelligent responses.

**Supported entity domains for local execution:**
- `light`, `cover`, `switch`, `media_player`, `input_select`
- Any entity with `on`/`off` states

# Pre-requisites

- **Home Assistant** ≥ 2025.8
- **Internet connectivity** (1min.ai API calls)
- **1min.ai API key** from [1min.ai](https://1min.ai)

# Installation

## Option 1 (Recommended)
- Have [HACS](https://hacs.xyz/) installed
- Click the button below to add the repository and install:

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=narfight&repository=1min.ai-hacs-integration&category=integration)

- Or search for "1min.ai" in HACS Integrations and click Install
- Restart Home Assistant

## Option 2
- In your Home Assistant config directory (`~/.homeassistant`), create `custom_components/oneminai/`
- Clone this repository into that directory
- Restart Home Assistant

## Option 3
```bash
cd ~/.homeassistant/custom_components
git clone https://github.com/narfight/1min.ai-hacs-integration.git oneminai
# Restart Home Assistant
```

# Configuration

Click the button below to start setup:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=oneminai)

Or manually:
1. [![Open your Home Assistant instance and show your integrations.](https://my.home-assistant.io/badges/integrations.svg)](https://my.home-assistant.io/redirect/integrations/)
2. Click "+ Create Integration"
3. Search for "1min.ai"
4. Enter your **1min.ai API key**
5. Click Submit

The integration is created with one **agent per specialisation** (subentries). On the integration card, **Add agent** lets you create more (several models, prompts or image settings side by side), and each agent has its own **Reconfigure** button. **Options** on the card only holds the API request timeout.

## Agents and their options

| Agent | Entity | Options |
|-------|--------|---------|
| **Conversation** (Assist) | `conversation.*` | model, system prompt, local control first, web search (+ number of sites, max words), history limit |
| **AI Task: data** | `ai_task.*` | model, response cache (`ai_task.generate_data`, attachments) |
| **AI Task: image** | `ai_task.*` | image model, size, quality (`ai_task.generate_image`) |
| **AI Task: decisions** | `ai_task.*` | model, response cache (`ai_task.evaluate`, attachments; needs Home Assistant 2026.11+) |

A decision agent has no image option, an image agent has no chat model: each only shows what it uses. Defaults: model `gpt-4o-mini`, image model `gpt-image-1-mini`, size `1024x1024`, quality `medium`, system prompt "answer in the user's language", local control `true`, web search `false` (3 sites, 1000 words), history 10.

Global option (integration **Options**): request timeout, `60` s by default (10 to 120).

### Caches

- **Model lists** (chat and image dropdowns) are kept for 1 h, and the last good list is reused if 1min.ai cannot be reached when the dropdown is opened.
- **Uploaded attachments** are not uploaded twice: the same file (same content, name and type) reuses its 1min.ai ids for 1 h.
- **Assist conversations** keep their 1min.ai conversation for 1 h of inactivity, also across a reload of the integration (changing an option). Changing the model or the system prompt of the agent starts a new one.
- **AI Task response cache** (*data* and *decisions* agents, option *Cache identical answers*, **off by default**): an identical request gets the previous answer for the given number of seconds instead of using credits again. The key is the model, the instructions/data and the attachments; the Home Assistant system prompt is not part of it. Only answers that could be parsed are kept, and the cache is emptied on restart or reconfiguration. Leave it at `0` when each call must be answered afresh.

## Supported Models

The **AI model** dropdown of an agent is filled from your 1min.ai account (`GET /openai/v1/models`). If that call fails, this indicative list is used instead (model IDs quoted in the [1min.ai docs](https://docs.1min.ai/docs/api/openai-compatible); any ID can be typed in the agent settings):

- **OpenAI**: `gpt-4o-mini`, `gpt-4o`, `gpt-4.1`, `gpt-4.1-mini`, `gpt-5`, `gpt-5-mini`
- **Other**: `deepseek-flash`, `qwen-plus`, `mistral-large-latest`

Image generation (AI Task): the **Image model** dropdown of an image agent is filled from 1min.ai (`GET /models?feature=IMAGE_GENERATOR`, the call made by the web app; it is not in the public API docs, so if your API key is refused the built-in list is used instead). The built-in list is the one returned by the web app (44 active models: GPT Image 2 / 2.5, Muse, Gemini, Grok Imagine, Qwen, Flux 2 and 1.x, Ideogram, Stable Diffusion, Magic Art, Leonardo, Recraft, Dzine). The public doc pages are out of date: `gpt-image-1-mini` for instance answers `UNSUPPORTED_MODEL`. Any ID can be typed. Only `gpt-image-*` models get `size`/`quality` from the options; other models receive the prompt only and may need extra parameters.

# Use it

The integration becomes your default Assist agent immediately after setup.

## Via Voice Assistant (Assist)

Simply speak to your Home Assistant:

```
"Turn on the living room"      → Executed locally (instant)
"What's the weather tomorrow?" → API call with web search
"Tell me a joke"               → Multi-model response
"Summarize the news"           → Web search + synthesis
```

## Via `oneminai.ask` Service

Call the integration directly from automations. Open your automations:

[![Open your Home Assistant instance and show your automations.](https://my.home-assistant.io/badges/automations.svg)](https://my.home-assistant.io/redirect/automations/)

Example automation:

```yaml
service: oneminai.ask
data:
  prompt: "Summarize the last 3 messages from my chat group"
  model: "gpt-4o"              # Optional, overrides config
  web_search: true             # Optional
response_variable: ia_response
```

Retrieve the response in a subsequent action:

```yaml
- service: notify.telegram
  data:
    message: "{{ ia_response.response }}"
```

## Via AI Task (`ai_task.generate_data`)

The integration adds three **AI Task** entities, one per agent: *data* ([`ai_task.generate_data`](https://www.home-assistant.io/integrations/ai_task/), free text or structured data, used by automations, scripts, template entities and the **Suggest** button), *image* (`ai_task.generate_image`) and *decisions* (`ai_task.evaluate`). In **Settings > System > AI**, pick the data agent for data generation, the image agent for image generation and the decisions agent under **Decisions** (Home Assistant 2026.11+). In an action, `entity_id` selects which agent runs, so several agents can coexist.

```yaml
action: ai_task.generate_data
data:
  task_name: "Garage door comment"
  instructions: "Write a funny reminder that the garage door is open."
response_variable: result
# -> {{ result.data }}
```

With `structure`, the JSON schema is added to the prompt and the answer is parsed (1min.ai has no native structured output), so a weak model may occasionally return invalid JSON. The task uses the model of the data agent, one stateless request each, without web search.

### Image generation

```yaml
action: ai_task.generate_image
data:
  task_name: "Weather picture"
  instructions: "New York when the weather is {{ states('weather.home') }}"
response_variable: generated_image
# -> {{ generated_image.url }}
```

The request runs as an asynchronous job on 1min.ai (`async: true`) and is polled until done (3 minutes max), then the image is downloaded from its signed URL. For `gpt-image-*` models the prompt is sent with `n`, `size` and `quality` (set in the image agent; the API rejects the request without `size` and `quality`). For any other image model only the prompt is sent, so it may need parameters this integration does not send. One image is generated per call and costs 1min.ai credits.

### Evaluate (Decisions)

```yaml
action: ai_task.evaluate
data:
  task_name: "Check delivery"
  state: "Your package was left at the front door."
  questions:
    delivered:
      type: noul
      instructions: "Has the package arrived?"
    location:
      type: choice
      instructions: "Where was the package left?"
      criteria:
        door: "At the front door"
        other: "Somewhere else"
    attention:
      type: score
      instructions: "How urgently does this need attention?"
      criteria: ["No action needed", "Action needed soon", "Immediate action needed"]
response_variable: evaluation
# -> {{ evaluation.answers.delivered.noul >= 0.9 }}
```

1min.ai has no log-probabilities: the probabilities are **stated by the model** in a JSON answer (normalised to sum to 1), not token likelihoods, so treat them as a rough confidence and keep thresholds conservative. `state` is sent as data the model must not obey; still, do not let untrusted text alone trigger sensitive actions. If the answer is incomplete or out of range, the action fails with an error rather than returning made-up values.

### Attachments (camera snapshots, PDFs)

`ai_task.generate_data` and `ai_task.evaluate` accept `attachments`. Each file is uploaded to 1min.ai through the Asset API, then sent with the prompt (images as `attachments.images`, other files as `attachments.files`). Use a **vision-capable model** in the agent for images (the default `gpt-4o-mini` is). Files over 20 MB are refused. 1min.ai documents no way to delete an uploaded asset, so they stay in your 1min.ai storage.

```yaml
action: ai_task.evaluate
data:
  task_name: "Check for a delivery driver"
  questions:
    delivery_driver:
      type: noul
      instructions: "Is the person at the front door delivering a package?"
  attachments:
    - media_content_id: media-source://camera/camera.front_door
      media_content_type: image/jpeg
response_variable: delivery
# -> {{ delivery.answers.delivery_driver.noul >= 0.9 }}
```

**Not supported:** attachments with `ai_task.generate_image` (the image agent does not accept them).

# Advanced

## Debugging

Enable debug logging by clicking here to view your logs:

[![Open your Home Assistant instance and show the logs.](https://my.home-assistant.io/badges/logs.svg)](https://my.home-assistant.io/redirect/logs/)

Then add to your `configuration.yaml`:

```yaml
logger:
  logs:
    oneminai: debug
```

Check the logs for detailed request/response traces.

## Events

The integration fires no public events (future enhancement).

## Single instance

Only one 1min.ai entry (one API key) can be configured. Change the model or prompt of an agent with its **Reconfigure** button, and the timeout from **Options**. An invalid API key triggers Home Assistant's re-authentication flow.

## Local-first and the Assist pipeline

The agent tries Assist's local intents itself (*Local Control First* option of the conversation agent). Home Assistant's pipeline also has a native **Prefer handling commands locally** setting; either one works, you don't need both.

# Troubleshooting

| Issue | Solution |
|-------|----------|
| **"Invalid API Key"** | Verify the key on [1min.ai dashboard](https://1min.ai), check internet connectivity |
| **"Timeout"** | Increase `Request Timeout` in the integration options (max 120s), check 1min.ai status |
| **No local intent match** | Normal behavior — falls back to 1min.ai API for non-home-automation queries |
| **No conversation history** | History is kept by 1min.ai per Assist conversation (1h of inactivity max); check the debug logs for `Created new conversation` / `Reusing conversation`. The system prompt is repeated every `history limit / 2` turns so it stays inside the history window |
| **Model not available** | Check your 1min.ai account plan; some models require paid subscriptions |

# Resources

- 📖 [1min.ai Documentation](https://docs.1min.ai/)
- 🐛 [Report Issues](https://github.com/narfight/1min.ai-hacs-integration/issues)  
- 💬 [GitHub Discussions](https://github.com/narfight/1min.ai-hacs-integration/discussions)

Or access Home Assistant resources:

[![Open your Home Assistant instance and show the developer tools.](https://my.home-assistant.io/badges/developer_states.svg)](https://my.home-assistant.io/redirect/developer_states/)

# License

MIT License - See LICENSE file

---

*This integration was created with Claude.ai*