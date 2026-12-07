DOMAIN = "oneminai"

API_BASE_URL = "https://api.1min.ai/api"
CHAT_ENDPOINT = f"{API_BASE_URL}/chat-with-ai"
CONVERSATIONS_ENDPOINT = f"{API_BASE_URL}/conversations"
FEATURES_ENDPOINT = f"{API_BASE_URL}/features"
RESULTS_ENDPOINT = f"{API_BASE_URL}/results"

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

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_WEB_SEARCH = False
DEFAULT_NUM_OF_SITE = 3
DEFAULT_MAX_WORD = 1000
DEFAULT_HISTORY_LIMIT = 10
DEFAULT_LOCAL_CONTROL = True
DEFAULT_REQUEST_TIMEOUT = 60
DEFAULT_IMAGE_MODEL = "gpt-image-1-mini"
DEFAULT_IMAGE_SIZE = "1024x1024"
DEFAULT_IMAGE_QUALITY = "medium"

# Image generation runs asynchronously on 1min.ai and is polled until done.
IMAGE_MAX_WAIT = 180  # seconds, total
IMAGE_POLL_INTERVAL = 2  # seconds
IMAGE_MAX_BYTES = 25 * 1024 * 1024
DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful voice assistant integrated into Home Assistant. "
    "Answer concisely and in the language of the user."
)

# Memory management
MAX_CONVERSATION_CACHE = 100
CONVERSATION_CACHE_TTL = 3600  # 1 hour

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

# Modèles d'image dont les paramètres par défaut sont documentés
SUPPORTED_IMAGE_MODELS = [
    "gpt-image-1-mini",
    "gpt-image-1",
    "gpt-image-2",
]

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
