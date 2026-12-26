export interface SetupStatus {
  bootstrap_completed: boolean;
  setup_completed: boolean;
  current_step: string;
  completed_steps: string[];
  steps: string[];
  language?: "es" | "en";
  locale?: string;
}

export interface SetupState {
  bootstrap_completed: boolean;
  setup_completed: boolean;
  completed_at: string | null;
  current_step: string;
  completed_steps: string[];
  data: Record<string, Record<string, unknown>>;
}

export interface AuthUser {
  id: number;
  username: string;
  role: "usuario" | "administrador" | "tecnico";
}

export interface HardwareSummary {
  hardware: {
    cpu: { model: string; architecture: string; threads: number };
    memory: { total_gib: number; available_gib: number; used_gib: number; swap_used_gib: number };
    disk: { free_gib: number; total_gib: number };
  };
  profile: { id: string; label: string; notes: string };
  pressure: {
    level: string;
    recommended_action: string;
    domotics_protected: boolean;
    budget: { safety_margin_gib: number; ai_budget_gib: number; effective_ollama_limit_mb: number };
  };
}

export interface DomoticsEntity {
  entity_id: string;
  domain: string;
  room: string | null;
  name_es: string;
  name_en: string;
  state: string;
  sensitive: boolean;
}

export interface AssistantResponse {
  status: string;
  language: "es" | "en";
  message: string;
  verified?: boolean;
  confirmation_token?: string;
  expires_at?: string;
  action?: { domain: string; service: string; entity_id: string };
  observed_state?: string;
}

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const resp = await fetch(`/api/v1${path}`, { ...options, headers });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-JSON
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export const api = {
  getSetupStatus: () => request<SetupStatus>("/setup/status"),
  getSetupState: (token: string) => request<SetupState>("/setup/state", {}, token),
  bootstrapAdmin: (pairing_code: string, username: string, password: string) =>
    request<{ access_token: string; user: AuthUser }>("/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify({ pairing_code, username, password }),
    }),
  login: (username: string, password: string) =>
    request<{ access_token: string; user: AuthUser }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: (token: string) => request<{ status: string }>("/auth/logout", { method: "POST" }, token),
  saveStep: (stepId: string, data: Record<string, unknown>, token: string) =>
    request<{ step: string; next_step: string; completed_steps: string[] }>(
      `/setup/step/${stepId}`,
      { method: "PUT", body: JSON.stringify({ data }) },
      token
    ),
  completeSetup: (token: string) =>
    request<{ setup_completed: boolean; completed_at: string }>(
      "/setup/complete",
      { method: "POST" },
      token
    ),
  setGlobalLanguage: (language: "es" | "en", token: string) =>
    request<{ language: "es" | "en"; locale: string }>(
      "/settings/global/language",
      { method: "PUT", body: JSON.stringify({ language }) },
      token
    ),
  getHardwareSummary: (token: string) => request<HardwareSummary>("/hardware/summary", {}, token),
  getHardwareMetrics: (token: string) =>
    request<{
      memory: { total_gib: number; available_gib: number; used_gib: number; swap_used_gib: number };
      pressure: { level: string; recommended_action: string; budget: { ai_budget_gib: number; safety_margin_gib: number } };
    }>("/hardware/metrics", {}, token),
  getEntities: (token: string) => request<DomoticsEntity[]>("/assistant/entities", {}, token),
  runEntityAction: (entity_id: string, service: string, language: "es" | "en", token: string) =>
    request<AssistantResponse>(
      "/assistant/action",
      { method: "POST", body: JSON.stringify({ entity_id, service, language }) },
      token
    ),
  sendAssistantMessage: (text: string, language: "es" | "en", token: string) =>
    request<AssistantResponse>(
      "/assistant/message",
      { method: "POST", body: JSON.stringify({ text, language }) },
      token
    ),
  confirmAssistantAction: (
    confirmation_token: string,
    approve: boolean,
    language: "es" | "en",
    token: string
  ) =>
    request<AssistantResponse>(
      "/assistant/confirm",
      { method: "POST", body: JSON.stringify({ confirmation_token, approve, language }) },
      token
    ),
  getModelsStatus: (token: string) =>
    request<{ ollama: { status: string; reachable: boolean }; active_model: string | null; installed: unknown[] }>(
      "/models/status",
      {},
      token
    ),
  getProviders: (token: string) =>
    request<{ allow_cloud_data: boolean; providers: { id: string; name: string; adapter: string; enabled: boolean }[] }>(
      "/providers",
      {},
      token
    ),
  getCatalogIntegrations: (token: string) =>
    request<{ id: string; kind: string; display_name: string; enabled: boolean; local_control: boolean }[]>(
      "/catalog/integrations",
      {},
      token
    ),
  getAuditLogs: (token: string) =>
    request<{ id: number; actor_role: string; action: string; target: string; result: string; created_at: string }[]>(
      "/audit?limit=12",
      {},
      token
    ),
};
