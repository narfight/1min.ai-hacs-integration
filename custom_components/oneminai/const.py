DOMAIN = "oneminai"

API_BASE_URL = "https://api.1min.ai/api"
CHAT_ENDPOINT = f"{API_BASE_URL}/chat-with-ai"
CONVERSATIONS_ENDPOINT = f"{API_BASE_URL}/conversations"
FEATURES_ENDPOINT = f"{API_BASE_URL}/features"
RESULTS_ENDPOINT = f"{API_BASE_URL}/results"
ASSETS_ENDPOINT = f"{API_BASE_URL}/assets"
# Image models, as used by the 1min.ai web app (not in the public API docs: tried with
# the API key, the built-in list is used if it is refused)
IMAGE_MODELS_ENDPOINT = "https://api.1min.ai/models?feature=IMAGE_GENERATOR"
# OpenAI-compatible catalog of chat models (Bearer auth, source of truth for chat IDs)
MODELS_ENDPOINT = "https://api.1min.ai/openai/v1/models"

CHAT_TYPE = "UNIFY_CHAT_WITH_AI"
IMAGE_TYPE = "IMAGE_GENERATOR"

CONF_API_KEY = "api_key"
CONF_MODEL = "model"
CONF_WEB_SEARCH = "web_search"
CONF_NUM_OF_SITE = "num_of_site"
CONF_MAX_WORD = "max_word"
CONF_HISTORY_LIMIT = "history_limit"
CONF_SYSTEM_PROMPT = "system_prompt"
CONF_LOCAL_CONTROL = "local_control"
CONF_REQUEST_TIMEOUT = "request_timeout"
CONF_IMAGE_MODEL = "image_model"
CONF_IMAGE_SIZE = "image_size"
CONF_IMAGE_QUALITY = "image_quality"
CONF_CACHE_TTL = "cache_ttl"

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_WEB_SEARCH = False
DEFAULT_NUM_OF_SITE = 3
DEFAULT_MAX_WORD = 1000
DEFAULT_HISTORY_LIMIT = 10
DEFAULT_LOCAL_CONTROL = True
DEFAULT_REQUEST_TIMEOUT = 60
DEFAULT_IMAGE_MODEL = "gpt-image-2"
DEFAULT_IMAGE_SIZE = "1024x1024"
DEFAULT_IMAGE_QUALITY = "medium"
# AI Task response cache (data / decisions): seconds, 0 = off. Opt-in because an
# identical request normally deserves a fresh answer.
DEFAULT_CACHE_TTL = 0

# Image generation runs asynchronously on 1min.ai and is polled until done.
IMAGE_MAX_WAIT = 180  # seconds, total
IMAGE_POLL_INTERVAL = 2  # seconds
IMAGE_MAX_BYTES = 25 * 1024 * 1024
# Attachments sent by ai_task (the Asset API accepts up to 50 MB)
ATTACHMENT_MAX_BYTES = 20 * 1024 * 1024
DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful voice assistant integrated into Home Assistant. "
    "Answer concisely and in the language of the user."
)

# Memory management
MAX_CONVERSATION_CACHE = 100
CONVERSATION_CACHE_TTL = 3600  # 1 hour of inactivity

# Model lists change rarely and the options flow asks for them every time it opens.
MODELS_CACHE_TTL = 3600
# Uploaded assets stay in the 1min.ai storage (no delete endpoint), so an
# identical file does not need to be uploaded again.
ASSET_CACHE_MAX = 32
ASSET_CACHE_TTL = 3600
# AI Task response cache (only used when the agent's cache_ttl option is > 0).
RESPONSE_CACHE_MAX = 64

# Liste indicative (IDs cités dans la doc 1min.ai, la liste réelle dépend du compte)
SUPPORTED_MODELS = [
    "gpt-4o-mini",
    "gpt-4o",
    "gpt-4.1",
    "gpt-4.1-mini",
    "gpt-5",
    "gpt-5-mini",
    "deepseek-flash",
    "qwen-plus",
    "mistral-large-latest",
]

# Image models offered by the 1min.ai web app for IMAGE_GENERATOR (ACTIVE ones, exact IDs
# from its own GET /models?feature=IMAGE_GENERATOR call). Built-in fallback: the options
# try the live list first (see OneMinAIClient.list_image_models). Some of these IDs differ
# from the public doc pages (e.g. gpt-image-1-mini and flux-pro are no longer offered).
# Any ID can still be typed in the options.
IMAGE_MODEL_LABELS: dict[str, str] = {
    "gpt-image-2": "GPT Image 2",
    "gpt-image-2.5-sunburst": "GPT Image 2.5 Sunburst",
    "gpt-image-2.5-flare": "GPT Image 2.5 Flare",
    "meta/muse-image": "Muse Image",
    "gemini-3.1-flash-image-preview": "Gemini 3.1 Flash Image (Nano Banana 2)",
    "gemini-3-pro-image-preview": "Gemini 3 Pro Image Preview",
    "grok-imagine-image": "Grok Imagine Image",
    "qwen-image-3.0-pro": "Qwen Image 3.0 Pro",
    "qwen-image-3.0": "Qwen Image 3.0",
    "qwen-image-2.1-pro": "Qwen Image 2.1 Pro",
    "qwen-image-2.1-turbo": "Qwen Image 2.1 Turbo",
    "black-forest-labs/flux-2-max": "Flux 2 Max",
    "black-forest-labs/flux-2-pro": "Flux 2 Pro",
    "black-forest-labs/flux-2-flex": "Flux 2 Flex",
    "black-forest-labs/flux-2-dev": "Flux 2 Dev",
    "black-forest-labs/flux-2-klein-9b": "Flux 2 Klein 9B",
    "black-forest-labs/flux-2-klein-4b": "Flux 2 Klein 4B",
    "black-forest-labs/flux-1.1-pro-ultra": "Flux 1.1 Pro Ultra",
    "black-forest-labs/flux-1.1-pro": "Flux Pro 1.1",
    "black-forest-labs/flux-krea-dev": "Flux Krea Dev",
    "black-forest-labs/flux-dev": "Flux Dev",
    "black-forest-labs/flux-dev-lora": "Flux Dev LoRA",
    "black-forest-labs/flux-schnell-lora": "Flux Schnell LoRA",
    "ideogram-4": "Ideogram 4.0",
    "ideogram-3": "Ideogram 3.0",
    "stable-image-ultra": "Stable Image Ultra",
    "stable-image": "Stable Image Core",
    "sd3.5-large": "Stable Diffusion 3.5 Large",
    "sd3.5-large-turbo": "Stable Diffusion 3.5 Large Turbo",
    "sd3.5-medium": "Stable Diffusion 3.5 Medium",
    "sd3.5-flash": "Stable Diffusion 3.5 Flash",
    "stable-diffusion-xl-1024-v1-0": "Stable Diffusion XL 1.0",
    "magic-art_7_0": "Magic Art 7.0",
    "magic-art_6_1": "Magic Art 6.1",
    "magic-art": "Magic Art 5.2",
    "recraft": "Recraft",
    "dzine": "Dzine AI",
    "6b645e3a-d64f-4341-a6d8-7a3690fbf042": "Leonardo Phoenix",
    "e71a1c2f-4f80-4800-934f-2c68979d8cc8": "Leonardo Anime XL",
    "b24e16ff-06e3-43eb-8d33-4416c2d75876": "Leonardo Lightning XL",
    "aa77f04e-3eec-4034-9c07-d0f619684628": "Leonardo Kino XL",
    "5c232a9e-9061-4777-980a-ddc8e65647c6": "Leonardo Vision XL",
    "2067ae52-33fd-4a82-bb92-c2c55e7d2786": "Leonardo AlbedoBase XL",
    "1e60896f-3c26-4296-8ecc-53e2afecc132": "Leonardo Diffusion XL",
}
SUPPORTED_IMAGE_MODELS = list(IMAGE_MODEL_LABELS)

# GPT image models: 1min.ai rejects the request (HTTP 400 MISSING_REQUIRED_FIELDS)
# when size and quality are missing, even though the docs list them as optional.
GPT_IMAGE_MODEL_PREFIX = "gpt-image"
SUPPORTED_IMAGE_SIZES = ["1024x1024", "1536x1024", "1024x1536"]
SUPPORTED_IMAGE_QUALITIES = ["low", "medium", "high"]

SERVICE_ASK = "ask"
ATTR_PROMPT = "prompt"
ATTR_MODEL = "model"
ATTR_WEB_SEARCH = "web_search"
ATTR_IMAGES = "images"
ATTR_CONVERSATION_ID = "conversation_id"

# Config subentries: one identity per specialisation, each with its own options.
SUBENTRY_CONVERSATION = "conversation"
SUBENTRY_AI_TASK_DATA = "ai_task_data"
SUBENTRY_AI_TASK_IMAGE = "ai_task_image"
SUBENTRY_AI_TASK_EVALUATE = "ai_task_evaluate"

DEFAULT_CONVERSATION_OPTIONS: dict[str, object] = {
    CONF_MODEL: DEFAULT_MODEL,
    CONF_SYSTEM_PROMPT: DEFAULT_SYSTEM_PROMPT,
    CONF_LOCAL_CONTROL: DEFAULT_LOCAL_CONTROL,
    CONF_WEB_SEARCH: DEFAULT_WEB_SEARCH,
    CONF_NUM_OF_SITE: DEFAULT_NUM_OF_SITE,
    CONF_MAX_WORD: DEFAULT_MAX_WORD,
    CONF_HISTORY_LIMIT: DEFAULT_HISTORY_LIMIT,
}
DEFAULT_AI_TASK_DATA_OPTIONS: dict[str, object] = {CONF_MODEL: DEFAULT_MODEL}
DEFAULT_AI_TASK_EVALUATE_OPTIONS: dict[str, object] = {CONF_MODEL: DEFAULT_MODEL}
DEFAULT_AI_TASK_IMAGE_OPTIONS: dict[str, object] = {
    CONF_IMAGE_MODEL: DEFAULT_IMAGE_MODEL,
    CONF_IMAGE_SIZE: DEFAULT_IMAGE_SIZE,
    CONF_IMAGE_QUALITY: DEFAULT_IMAGE_QUALITY,
}

DEFAULT_SUBENTRY_OPTIONS: dict[str, dict[str, object]] = {
    SUBENTRY_CONVERSATION: DEFAULT_CONVERSATION_OPTIONS,
    SUBENTRY_AI_TASK_DATA: DEFAULT_AI_TASK_DATA_OPTIONS,
    SUBENTRY_AI_TASK_IMAGE: DEFAULT_AI_TASK_IMAGE_OPTIONS,
    SUBENTRY_AI_TASK_EVALUATE: DEFAULT_AI_TASK_EVALUATE_OPTIONS,
}
DEFAULT_SUBENTRY_TITLES: dict[str, str] = {
    SUBENTRY_CONVERSATION: "1min.ai",
    SUBENTRY_AI_TASK_DATA: "1min.ai Data",
    SUBENTRY_AI_TASK_IMAGE: "1min.ai Image",
    SUBENTRY_AI_TASK_EVALUATE: "1min.ai Decisions",
}
