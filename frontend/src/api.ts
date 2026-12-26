export interface SetupStatus {
  bootstrap_completed: boolean;
  setup_completed: boolean;
  current_step: string;
  completed_steps: string[];
  steps: string[];
}

export interface SetupState {
  bootstrap_completed: boolean;
  setup_completed: boolean;
  completed_at: string | null;
  current_step: string;
  completed_steps: string[];
  data: Record<string, Record<string, unknown>>;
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
    let detail = `Error HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export const api = {
  getSetupStatus: () => request<SetupStatus>("/setup/status"),
  getSetupState: (token: string) => request<SetupState>("/setup/state", {}, token),
  bootstrapAdmin: (pairing_code: string, username: string, password: string) =>
    request<{ access_token: string }>("/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify({ pairing_code, username, password }),
    }),
  login: (username: string, password: string) =>
    request<{ access_token: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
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
  getHardwareSummary: (token: string) => request<HardwareSummary>("/hardware/summary", {}, token),
};
