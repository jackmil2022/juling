import type {
AgentCredential,
AgentCredentialTier,
CreateAgentCredentialRequest,
PresetProvidersResponse,
TestConnectionRequest,
TestConnectionResponse,
UpdateAgentCredentialRequest,
} from "@/types/agent-credential";
import {
requestJson
} from "./client";


export async function listAgentPresetProviders(options: { signal?: AbortSignal } = {}): Promise<PresetProvidersResponse> {
  return requestJson("/agent/preset-providers", { signal: options.signal });
}

export async function listAgentCredentials(options: { signal?: AbortSignal } = {}): Promise<{ credentials: AgentCredential[] }> {
  return requestJson("/agent/credentials", { signal: options.signal });
}

export async function createAgentCredential(
  data: CreateAgentCredentialRequest,
): Promise<AgentCredential> {
  return requestJson("/agent/credentials", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export async function updateAgentCredential(
  id: number,
  data: UpdateAgentCredentialRequest,
): Promise<AgentCredential> {
  return requestJson(`/agent/credentials/${id}`, {
    method: "PATCH",
    body: JSON.stringify(data),
  });
}

/** 为单个档位选择模型条目（`entryBinding` 为「模型厂商/官方模型名」）；返回更新后的凭证。 */
export async function bindAgentCredentialTier(
  id: number,
  tier: AgentCredentialTier,
  entryBinding: string,
): Promise<AgentCredential> {
  return requestJson(`/agent/credentials/${id}/tiers/${tier}/binding`, {
    method: "PUT",
    body: JSON.stringify({ entry_binding: entryBinding }),
  });
}

/** 解除单个档位的绑定，回到按模型名自动对应；返回更新后的凭证。 */
export async function unbindAgentCredentialTier(id: number, tier: AgentCredentialTier): Promise<AgentCredential> {
  return requestJson(`/agent/credentials/${id}/tiers/${tier}/binding`, { method: "DELETE" });
}

export async function deleteAgentCredential(id: number): Promise<void> {
  return requestJson(`/agent/credentials/${id}`, { method: "DELETE" });
}

export async function activateAgentCredential(id: number): Promise<{ active_id: number }> {
  return requestJson(`/agent/credentials/${id}/activate`, { method: "POST" });
}

export async function testAgentCredential(id: number): Promise<TestConnectionResponse> {
  return requestJson(`/agent/credentials/${id}/test`, { method: "POST" });
}

export async function testAgentConnectionDraft(
  data: TestConnectionRequest,
): Promise<TestConnectionResponse> {
  return requestJson("/agent/test-connection", {
    method: "POST",
    body: JSON.stringify(data),
  });
}
