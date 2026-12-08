"""文本生成服务层公共 API。"""

from app.integrations.backends.text_backends.base import (
    TEXT_TASK_TIERS,
    VISION_REQUIRED_TASKS,
    ImageInput,
    TextBackend,
    TextCapability,
    TextGenerationRequest,
    TextGenerationResult,
    TextTaskTier,
    TextTaskType,
)
from app.integrations.backends.text_backends.registry import create_backend, get_registered_backends, register_backend

__all__ = [
    "TEXT_TASK_TIERS",
    "VISION_REQUIRED_TASKS",
    "ImageInput",
    "TextBackend",
    "TextCapability",
    "TextGenerationRequest",
    "TextGenerationResult",
    "TextTaskTier",
    "TextTaskType",
    "create_backend",
    "get_registered_backends",
    "register_backend",
]

# Backend auto-registration
from app.integrations.backends.providers import PROVIDER_GEMINI
from app.integrations.backends.text_backends.gemini import GeminiTextBackend

register_backend(PROVIDER_GEMINI, GeminiTextBackend)

from app.integrations.backends.providers import PROVIDER_ARK, PROVIDER_ARK_AGENT_PLAN
from app.integrations.backends.text_backends.ark import ArkTextBackend

register_backend(PROVIDER_ARK, ArkTextBackend)
register_backend(PROVIDER_ARK_AGENT_PLAN, ArkTextBackend)

from app.integrations.backends.providers import PROVIDER_GROK
from app.integrations.backends.text_backends.grok import GrokTextBackend

register_backend(PROVIDER_GROK, GrokTextBackend)

from app.integrations.backends.providers import PROVIDER_OPENAI
from app.integrations.backends.text_backends.openai import OpenAITextBackend

register_backend(PROVIDER_OPENAI, OpenAITextBackend)

from app.integrations.backends.text_backends.openai_responses import OpenAIResponsesTextBackend

# 内置 openai 的文本经 Responses 调用；按调用通道而非 provider 命名，provider 名仍由构造参数决定。
register_backend("openai-responses", OpenAIResponsesTextBackend)

from app.integrations.backends.providers import PROVIDER_AGNES
from app.integrations.backends.text_backends.agnes import AgnesTextBackend

register_backend(PROVIDER_AGNES, AgnesTextBackend)
