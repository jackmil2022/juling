"""HTTP schemas for agent config."""

from __future__ import annotations

from typing import Literal

from app.agent_harness.credential_tiers import Tier
from pydantic import BaseModel, Field


class PresetProviderResponse(BaseModel):
    id: str
    display_name: str
    icon_key: str
    messages_url: str
    discovery_url: str | None
    default_model: str
    suggested_models: list[str]
    docs_url: str | None
    api_key_url: str | None
    notes: str | None
    api_key_pattern: str | None
    is_recommended: bool


class PresetProvidersResponse(BaseModel):
    providers: list[PresetProviderResponse]
    custom_sentinel_id: str


class TierStatusResponse(BaseModel):
    """一个档位的定价状态，按当前目录现查。``model_name`` 为 None 表示档位留空、由 CLI 决定调用的模型。"""

    tier: Tier
    model_name: str | None
    entry_display_name: str | None
    manually_bound: bool
    # 档位存着绑定、但所绑条目已不在目录里：对应关系已回到按模型名，界面仍须能解除这条绑定。
    binding_stale: bool
    priced: bool


class CredentialResponse(BaseModel):
    id: int
    preset_id: str
    display_name: str
    icon_key: str | None
    base_url: str
    protocol: Literal["anthropic", "openai"]
    api_key_masked: str
    model: str | None
    haiku_model: str | None
    sonnet_model: str | None
    opus_model: str | None
    subagent_model: str | None
    multiplier: float
    # 主模型、haiku、sonnet、opus、子智能体五个档位实际调用的模型名与定价状态，顺序固定。
    tiers: list[TierStatusResponse]
    is_active: bool
    created_at: str | None


class CredentialListResponse(BaseModel):
    credentials: list[CredentialResponse]


class CreateCredentialRequest(BaseModel):
    preset_id: str
    protocol: Literal["anthropic", "openai"] = "anthropic"
    display_name: str | None = None
    base_url: str | None = None
    # 与 from_custom_provider_id 二选一：给出供应商 id 时密钥由服务端从该供应商复制
    api_key: str | None = None
    from_custom_provider_id: int | None = None
    model: str | None = None
    haiku_model: str | None = None
    sonnet_model: str | None = None
    opus_model: str | None = None
    subagent_model: str | None = None
    # Agent 凭证倍率（docs/adr/0100）：订阅制网关可填 0，费用记 0。
    multiplier: float = Field(default=1.0, ge=0, allow_inf_nan=False)
    # 档位 → 条目绑定（「模型厂商/官方模型名」，docs/adr/0105）；值为 null 的档位忽略。
    tier_bindings: dict[Tier, str | None] | None = None
    activate: bool | None = None  # None = 自动 (无 active 时自动 set active)


class UpdateCredentialRequest(BaseModel):
    protocol: Literal["anthropic", "openai"] | None = None
    display_name: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    haiku_model: str | None = None
    sonnet_model: str | None = None
    opus_model: str | None = None
    subagent_model: str | None = None
    multiplier: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    # 按档位合并：给出的档位设为该条目，值为 null 的档位解除绑定，没给出的档位保持不变。
    tier_bindings: dict[Tier, str | None] | None = None


class TierBindingRequest(BaseModel):
    """给一个档位选择模型条目：「模型厂商/官方模型名」，须是目录里当前存在的文本模型条目。"""

    entry_binding: str


class ActivateResponse(BaseModel):
    active_id: int


class ProbeResultModel(BaseModel):
    success: bool
    status_code: int | None
    latency_ms: int | None
    error: str | None


class SuggestionModel(BaseModel):
    kind: Literal["check_api_key", "run_discovery", "see_docs"]
    suggested_value: str | None = None


class TestConnectionResponseModel(BaseModel):
    overall: Literal["ok", "fail"]
    messages_probe: ProbeResultModel | None
    diagnosis: str | None
    suggestion: SuggestionModel | None
    messages_url: str


class TestConnectionRequest(BaseModel):
    preset_id: str | None = None
    base_url: str | None = None
    api_key: str
    model: str | None = None
    protocol: Literal["anthropic", "openai"] = "anthropic"
