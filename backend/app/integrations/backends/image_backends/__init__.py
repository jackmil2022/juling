"""图片生成服务层公共 API。"""

from app.integrations.backends.image_backends.base import (
    ImageBackend,
    ImageCapability,
    ImageCapabilityError,
    ImageGenerationRequest,
    ImageGenerationResult,
    ReferenceImage,
)
from app.integrations.backends.image_backends.registry import create_backend, get_registered_backends, register_backend

__all__ = [
    "ImageBackend",
    "ImageCapability",
    "ImageCapabilityError",
    "ImageGenerationRequest",
    "ImageGenerationResult",
    "ReferenceImage",
    "create_backend",
    "get_registered_backends",
    "register_backend",
]
# Backend auto-registration
from app.integrations.backends.image_backends.gemini import GeminiImageBackend
from app.integrations.backends.providers import PROVIDER_ARK, PROVIDER_ARK_AGENT_PLAN, PROVIDER_GEMINI

register_backend(PROVIDER_GEMINI, GeminiImageBackend)

from app.integrations.backends.image_backends.ark import ArkImageBackend

register_backend(PROVIDER_ARK, ArkImageBackend)
register_backend(PROVIDER_ARK_AGENT_PLAN, ArkImageBackend)

from app.integrations.backends.image_backends.grok import GrokImageBackend
from app.integrations.backends.providers import PROVIDER_GROK

register_backend(PROVIDER_GROK, GrokImageBackend)

from app.integrations.backends.image_backends.openai import OpenAIImageBackend
from app.integrations.backends.providers import PROVIDER_OPENAI

register_backend(PROVIDER_OPENAI, OpenAIImageBackend)

from app.integrations.backends.image_backends.vidu import ViduImageBackend
from app.integrations.backends.providers import PROVIDER_VIDU

register_backend(PROVIDER_VIDU, ViduImageBackend)

from app.integrations.backends.image_backends.dashscope import DashScopeImageBackend
from app.integrations.backends.providers import PROVIDER_DASHSCOPE

register_backend(PROVIDER_DASHSCOPE, DashScopeImageBackend)

from app.integrations.backends.image_backends.minimax import MiniMaxImageBackend
from app.integrations.backends.providers import PROVIDER_MINIMAX

register_backend(PROVIDER_MINIMAX, MiniMaxImageBackend)

from app.integrations.backends.image_backends.kling import KLING_IMAGE_BACKENDS, KlingImageBackend
from app.integrations.backends.providers import PROVIDER_KLING

register_backend(PROVIDER_KLING, KlingImageBackend)

from app.integrations.backends.image_backends.agnes import AgnesTierImageBackend
from app.integrations.backends.providers import PROVIDER_AGNES

register_backend(PROVIDER_AGNES, AgnesTierImageBackend)

# 按请求约定拆分的图片端点，预估与执行共用同一个类。
from app.integrations.backends.image_backends.agnes import AGNES_IMAGE_BACKENDS
from app.integrations.backends.image_backends.ark import SEEDREAM_BACKENDS
from app.integrations.backends.image_backends.dashscope import DASHSCOPE_IMAGE_BACKENDS
from app.integrations.backends.image_backends.minimax import MINIMAX_IMAGE_BACKENDS

for _endpoint, _backend in {
    **SEEDREAM_BACKENDS,
    **DASHSCOPE_IMAGE_BACKENDS,
    **AGNES_IMAGE_BACKENDS,
    **KLING_IMAGE_BACKENDS,
    **MINIMAX_IMAGE_BACKENDS,
}.items():
    register_backend(_endpoint, _backend)
