import { useEffect, useMemo, useState } from "react";
import { api, HardwareSummary, SetupStatus } from "./api";
import { StepIndicator } from "./components/StepIndicator";
import { Dashboard } from "./Dashboard";
import { TIMEZONE_GROUPS } from "./data/timezones";
import { Lang, TEXT } from "./i18n";

const LOGO_URL = "./osvn-innova-logo.png";

const STEPS = [
  { id: "bootstrap", label: "Acceso" },
  { id: "home", label: "Vivienda" },
  { id: "network", label: "Red" },
  { id: "hardware", label: "Hardware" },
  { id: "homeassistant", label: "Domótica" },
  { id: "ai", label: "IA" },
  { id: "brands", label: "Protocolos" },
  { id: "review", label: "Finalizar" },
];

const OPTIONAL_PROTOCOLS = [
  { id: "Wi-Fi / LAN", label: "Wi-Fi / LAN", desc: "Red local de tu casa" },
  { id: "Zigbee2MQTT", label: "Zigbee", desc: "Focos y sensores (Zigbee2MQTT)" },
  { id: "Thread", label: "Thread", desc: "Red en malla de bajo consumo" },
  { id: "Matter", label: "Matter", desc: "Estándar universal compatible" },
  { id: "Z-Wave JS", label: "Z-Wave", desc: "Interruptores y cerraduras (Z-Wave JS)" },
  { id: "BLE", label: "Bluetooth (BLE)", desc: "Sensores de corto alcance" },
  { id: "ONVIF / RTSP", label: "Cámaras (ONVIF / RTSP)", desc: "Video local compatible" },
];

export default function App() {
  const isDashboardRoute =
    typeof window !== "undefined" && window.location.pathname.startsWith("/dashboard");
  const [globalLang, setGlobalLang] = useState<Lang>("es");
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [token, setToken] = useState<string>("");
  const [currentStep, setCurrentStep] = useState("bootstrap");
  const [completedSteps, setCompletedSteps] = useState<string[]>([]);
  const [hardware, setHardware] = useState<HardwareSummary | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Step 1: Bootstrap / Login
  const [pairingCode, setPairingCode] = useState("");
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");

  // Step 2: Home
  const [homeName, setHomeName] = useState("Mi Hogar");
  const [locale, setLocale] = useState("es-MX");
  const [timezone, setTimezone] = useState("America/Mexico_City");

  // Step 3: Network
  const [mode, setMode] = useState<"server" | "kiosk">("server");
  const [hostname, setHostname] = useState("homeai");

  // Step 5: Home Assistant (token kept only in React memory)
  const [haUrl, setHaUrl] = useState("http://homeassistant:8123");
  const [haToken, setHaToken] = useState("");
  const [haTokenConfigured, setHaTokenConfigured] = useState(false);

  // Step 6: AI (no hardcoded external URLs)
  const [aiMode, setAiMode] = useState<"auto" | "manual" | "later">("later");
  const [aiEndpoint, setAiEndpoint] = useState("");
  const [aiModel, setAiModel] = useState("");
  const [aiKey, setAiKey] = useState("");
  const [aiKeyConfigured, setAiKeyConfigured] = useState(false);

  // Step 7: Protocols
  const [selectedBrands, setSelectedBrands] = useState<string[]>([]);

  useEffect(() => {
    api
      .getSetupStatus()
      .then((s) => {
        setStatus(s);
        if (s.language === "en" || s.language === "es") {
          setGlobalLang(s.language);
        }
        setCompletedSteps(s.completed_steps);
        setCurrentStep(s.setup_completed ? "review" : "bootstrap");
      })
      .catch((err) => setError(err instanceof Error ? err.message : "No se pudo conectar al Core"));
  }, []);

  useEffect(() => {
    if (token && currentStep === "hardware" && !hardware) {
      api
        .getHardwareSummary(token)
        .then(setHardware)
        .catch((err) => setError(err instanceof Error ? err.message : "Error al leer hardware"));
    }
  }, [token, currentStep, hardware]);

  const maxReachableIndex = useMemo(() => {
    const idxList = completedSteps.map((id) => STEPS.findIndex((s) => s.id === id));
    const currentIdx = STEPS.findIndex((s) => s.id === currentStep);
    return Math.max(1, currentIdx, ...idxList.map((i) => Math.min(STEPS.length - 1, i + 1)));
  }, [completedSteps, currentStep]);

  const goBack = () => {
    setError("");
    const idx = STEPS.findIndex((s) => s.id === currentStep);
    if (idx > 1) {
      setCurrentStep(STEPS[idx - 1].id);
    }
  };

  const selectStep = (stepId: string) => {
    if (!token || stepId === "bootstrap") return;
    setError("");
    setCurrentStep(stepId);
  };

  const resumeFromBackend = async (accessToken: string) => {
    const state = await api.getSetupState(accessToken);
    setCompletedSteps(state.completed_steps);
    if (state.setup_completed) {
      setStatus((prev) => (prev ? { ...prev, setup_completed: true } : prev));
      setCurrentStep("review");
      return;
    }

    const home = state.data.home as Record<string, string> | undefined;
    if (home) {
      if (home.home_name) setHomeName(home.home_name);
      if (home.locale) setLocale(home.locale);
      if (home.timezone) setTimezone(home.timezone);
    }

    const net = state.data.network as Record<string, string> | undefined;
    if (net) {
      if (net.mode === "server" || net.mode === "kiosk") setMode(net.mode);
      if (net.hostname) setHostname(net.hostname);
    }

    const ha = state.data.homeassistant as Record<string, unknown> | undefined;
    if (ha) {
      if (typeof ha.url === "string" && ha.url) setHaUrl(ha.url);
      if (typeof ha.token_configured === "boolean") setHaTokenConfigured(ha.token_configured);
    }

    const ai = state.data.ai as Record<string, unknown> | undefined;
    if (ai) {
      if (ai.mode === "auto" || ai.mode === "manual" || ai.mode === "later") setAiMode(ai.mode);
      if (typeof ai.endpoint === "string") setAiEndpoint(ai.endpoint);
      if (typeof ai.model === "string") setAiModel(ai.model);
      if (typeof ai.api_key_configured === "boolean") setAiKeyConfigured(ai.api_key_configured);
    }

    const brands = state.data.brands as Record<string, unknown> | undefined;
    if (brands && Array.isArray(brands.selected)) {
      setSelectedBrands(brands.selected.map(String));
    }

    const next = state.current_step === "bootstrap" ? "home" : state.current_step;
    setCurrentStep(next);
  };

  const runAction = async (fn: () => Promise<void>) => {
    setError("");
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ocurrió un error");
    } finally {
      setBusy(false);
    }
  };

  const saveAndNext = async (stepId: string, data: Record<string, unknown>) => {
    await runAction(async () => {
      const res = await api.saveStep(stepId, data, token);
      setCompletedSteps(res.completed_steps);
      setCurrentStep(res.next_step);
      if (stepId === "home") {
        setGlobalLang(String(data.locale || "es-MX").toLowerCase().startsWith("en") ? "en" : "es");
      }
      if (stepId === "homeassistant") {
        if (haToken && !data.skipped) setHaTokenConfigured(true);
        setHaToken("");
      }
      if (stepId === "ai") {
        if (aiKey && data.mode === "manual") setAiKeyConfigured(true);
        setAiKey("");
      }
    });
  };

  const renderBrandHeader = (subtitle: string) => (
    <header className="mb-7 flex flex-col items-center text-center">
      <img
        src={LOGO_URL}
        alt="OSVN INNOVA — Tu opción inteligente"
        className="mb-5 h-10 sm:h-11 w-auto object-contain"
      />
      <span className="mb-3 inline-flex items-center gap-2 rounded-full border border-emerald-600/20 bg-emerald-50 px-3 py-1 text-[11px] font-medium uppercase tracking-[0.18em] text-emerald-700">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
        {TEXT[globalLang].setupBadge}
      </span>
      <h1 className="text-3xl sm:text-[34px] font-semibold tracking-tight text-slate-900">
        {globalLang === "en" ? "Initial setup" : "Asistente inicial"}
      </h1>
      <p className="mt-2 max-w-md text-sm text-slate-600">{subtitle}</p>
    </header>
  );

  if (isDashboardRoute) {
    return <Dashboard initialLang={globalLang} onGlobalLangChange={setGlobalLang} />;
  }

  if (status?.setup_completed) {
    const t = TEXT[globalLang];
    return (
      <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-4 py-12">
        {renderBrandHeader(
          globalLang === "en"
            ? "Your local home server is ready and protected."
            : "Tu servidor doméstico local está listo y protegido."
        )}
        <div className="glass-card p-6 sm:p-8">
          <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-emerald-500/50 to-transparent" />
          <div className="flex items-start gap-3.5">
            <div className="mt-0.5 flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600 ring-1 ring-emerald-500/25">
              <svg className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                <path
                  fillRule="evenodd"
                  d="M16.704 5.29a1 1 0 010 1.415l-7.25 7.25a1 1 0 01-1.415 0l-3.25-3.25a1 1 0 111.415-1.415l2.543 2.543 6.542-6.543a1 1 0 011.415 0z"
                  clipRule="evenodd"
                />
              </svg>
            </div>
            <div>
              <h2 className="text-xl font-semibold text-slate-900">{t.setupDoneTitle}</h2>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{t.setupDoneBody}</p>
            </div>
          </div>
          <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <a href="/dashboard/" className="btn-primary flex items-center justify-center">
              {t.openDashboard}
            </a>
            <a href="/" className="btn-secondary flex items-center justify-center">
              {t.openHA}
            </a>
          </div>
        </div>
        <footer className="mt-7 text-center text-xs text-slate-600">{t.footer}</footer>
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col justify-center px-4 py-8 sm:py-12">
      {renderBrandHeader("Configura tu servidor local desde el celular, paso a paso y sin terminal.")}

      <div className="glass-card p-6 sm:p-8">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-emerald-500/45 to-transparent" />

        <StepIndicator
          steps={STEPS}
          currentStep={currentStep}
          completedSteps={completedSteps}
          canNavigate={Boolean(token)}
          maxReachableIndex={maxReachableIndex}
          onSelectStep={selectStep}
        />

        {error && (
          <div className="mb-5 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {currentStep === "bootstrap" && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void runAction(async () => {
                const res = status?.bootstrap_completed
                  ? await api.login(username, password)
                  : await api.bootstrapAdmin(pairingCode, username, password);
                setToken(res.access_token);
                setStatus((prev) => (prev ? { ...prev, bootstrap_completed: true } : prev));
                await resumeFromBackend(res.access_token);
              });
            }}
          >
            <div>
              <h2 className="text-xl font-semibold text-slate-900">
                {status?.bootstrap_completed ? "Iniciar sesión" : "Vinculación segura y administrador"}
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                {status?.bootstrap_completed
                  ? "Ingresa con tu cuenta de administrador para continuar o ajustar tu configuración."
                  : "Crea el primer administrador usando el código temporal generado en el primer arranque."}
              </p>
            </div>
            {!status?.bootstrap_completed && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  Código de vinculación
                </label>
                <input
                  required
                  value={pairingCode}
                  onChange={(e) => setPairingCode(e.target.value)}
                  className="field-input font-mono"
                  placeholder="Ej. AbCdEf123456"
                />
              </div>
            )}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Usuario administrador
              </label>
              <input
                required
                minLength={3}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="field-input"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">Contraseña</label>
              <input
                required
                minLength={8}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="field-input"
                placeholder="Mínimo 8 caracteres"
              />
            </div>
            <button disabled={busy} className="btn-primary mt-2 w-full">
              {busy
                ? "Verificando..."
                : status?.bootstrap_completed
                ? "Continuar →"
                : "Crear administrador →"}
            </button>
          </form>
        )}

        {currentStep === "home" && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold text-slate-900">
                Vivienda, idioma y zona horaria
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Personaliza la identidad y región de tu instalación.
              </p>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Nombre de la vivienda
              </label>
              <input
                value={homeName}
                onChange={(e) => setHomeName(e.target.value)}
                className="field-input"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">Idioma</label>
              <select
                value={locale}
                onChange={(e) => setLocale(e.target.value)}
                className="field-input"
              >
                <option value="es-MX">Español (México)</option>
                <option value="es-ES">Español (España)</option>
                <option value="en-US">English (US)</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">Zona horaria</label>
              <select
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                className="field-input"
              >
                {TIMEZONE_GROUPS.map((group) => (
                  <optgroup key={group.region} label={group.region}>
                    {group.options.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </div>
            <div className="pt-2">
              <button
                disabled={busy}
                onClick={() => void saveAndNext("home", { home_name: homeName, locale, timezone })}
                className="btn-primary w-full"
              >
                {busy ? "Guardando..." : "Guardar y continuar →"}
              </button>
            </div>
          </div>
        )}

        {currentStep === "network" && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold text-slate-900">Red y modo de operación</h2>
              <p className="mt-1 text-xs text-slate-500">
                Elige si el equipo operará como servidor sin pantalla o con panel táctil local.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              {(["server", "kiosk"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMode(m)}
                  className={`min-h-[76px] rounded-2xl border p-4 text-left text-sm transition ${
                    mode === m
                      ? "border-emerald-500 bg-emerald-50 text-emerald-950 ring-2 ring-emerald-500/20"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <div className="font-semibold">
                    {m === "server" ? "Servidor" : "Panel / Kiosco"}
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">
                    {m === "server" ? "Sin pantalla local" : "Con pantalla táctil"}
                  </div>
                </button>
              ))}
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Nombre del equipo (hostname)
              </label>
              <input
                value={hostname}
                onChange={(e) => setHostname(e.target.value)}
                className="field-input font-mono"
              />
            </div>
            <div className="flex gap-3 pt-2">
              <button type="button" onClick={goBack} className="btn-secondary">
                ← Atrás
              </button>
              <button
                disabled={busy}
                onClick={() => void saveAndNext("network", { mode, hostname })}
                className="btn-primary flex-1"
              >
                {busy ? "Guardando..." : "Guardar y continuar →"}
              </button>
            </div>
          </div>
        )}

        {currentStep === "hardware" && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold text-slate-900">Hardware detectado</h2>
              <p className="mt-1 text-xs text-slate-500">
                Perfil de recursos y presupuesto de IA asignado automáticamente.
              </p>
            </div>
            {!hardware ? (
              <div className="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-sm text-slate-500">
                Analizando CPU, RAM y presupuesto de IA...
              </div>
            ) : (
              <div className="grid gap-3 rounded-2xl border border-slate-200 bg-slate-50/80 p-4 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-500">Perfil asignado</span>
                  <span className="rounded-full bg-emerald-100 px-3 py-0.5 text-xs font-semibold text-emerald-800">
                    {hardware.profile.label}
                  </span>
                </div>
                <div className="h-px bg-slate-200/80" />
                <p className="text-xs text-slate-700">
                  <span className="text-slate-500">CPU:</span> {hardware.hardware.cpu.model}
                </p>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-xl border border-slate-200 bg-white p-3">
                    <div className="text-slate-500">RAM disponible</div>
                    <div className="mt-0.5 text-base font-semibold text-slate-900">
                      {hardware.hardware.memory.available_gib} / {hardware.hardware.memory.total_gib}{" "}
                      <span className="text-xs font-normal text-slate-500">GiB</span>
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-3">
                    <div className="text-slate-500">Presupuesto IA (B)</div>
                    <div className="mt-0.5 text-base font-semibold text-sky-700">
                      {hardware.pressure.budget.ai_budget_gib}{" "}
                      <span className="text-xs font-normal text-slate-500">
                        GiB (M: {hardware.pressure.budget.safety_margin_gib})
                      </span>
                    </div>
                  </div>
                </div>
                <p className="text-xs font-medium text-emerald-700">
                  Prioridad domótica protegida ({hardware.pressure.level} →{" "}
                  {hardware.pressure.recommended_action})
                </p>
              </div>
            )}
            <div className="flex gap-3 pt-2">
              <button type="button" onClick={goBack} className="btn-secondary">
                ← Atrás
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  void saveAndNext("hardware", {
                    acknowledged: true,
                    profile_id: hardware?.profile.id ?? "",
                  })
                }
                className="btn-primary flex-1"
              >
                {busy ? "Guardando..." : "Continuar →"}
              </button>
            </div>
          </div>
        )}

        {currentStep === "homeassistant" && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold text-slate-900">
                Integración con Home Assistant
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                El token se cifra en el servidor y jamás se guarda en tu navegador.
              </p>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">URL interna</label>
              <input
                value={haUrl}
                onChange={(e) => setHaUrl(e.target.value)}
                className="field-input font-mono"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Token de larga duración (opcional)
              </label>
              <input
                type="password"
                value={haToken}
                onChange={(e) => setHaToken(e.target.value)}
                className="field-input"
                placeholder={
                  haTokenConfigured ? "Ya configurado (escribe para reemplazar)" : "Puedes añadirlo después"
                }
              />
            </div>
            <div className="flex flex-wrap gap-2.5 pt-2">
              <button type="button" onClick={goBack} className="btn-secondary">
                ← Atrás
              </button>
              <button
                disabled={busy}
                onClick={() => void saveAndNext("homeassistant", { skipped: true, url: haUrl })}
                className="btn-secondary flex-1"
              >
                Después
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  void saveAndNext("homeassistant", { skipped: false, url: haUrl, token: haToken })
                }
                className="btn-primary flex-1"
              >
                {busy ? "Guardando..." : "Guardar →"}
              </button>
            </div>
          </div>
        )}

        {currentStep === "ai" && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold text-slate-900">Configuración de IA</h2>
              <p className="mt-1 text-xs text-slate-500">
                La domótica local funciona siempre, incluso sin modelos de IA ni Internet.
              </p>
            </div>
            <div className="space-y-2.5">
              {[
                { id: "auto", label: "Automática", desc: "Selección segura según tu RAM (Model Manager)" },
                { id: "manual", label: "Manual", desc: "Define endpoint y modelo configurable" },
                { id: "later", label: "Configurar después", desc: "Opera solo domótica local sin IA" },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setAiMode(opt.id as "auto" | "manual" | "later")}
                  className={`w-full rounded-2xl border p-4 text-left text-sm transition ${
                    aiMode === opt.id
                      ? "border-emerald-500 bg-emerald-50 text-emerald-950 ring-2 ring-emerald-500/20"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <div className="font-semibold">{opt.label}</div>
                  <div className="mt-0.5 text-xs text-slate-500">{opt.desc}</div>
                </button>
              ))}
            </div>
            {aiMode === "manual" && (
              <div className="space-y-3 pt-1">
                <input
                  value={aiEndpoint}
                  onChange={(e) => setAiEndpoint(e.target.value)}
                  placeholder="Endpoint del proveedor (sin URL fija)"
                  className="field-input"
                />
                <input
                  value={aiModel}
                  onChange={(e) => setAiModel(e.target.value)}
                  placeholder="Nombre del modelo"
                  className="field-input"
                />
                <input
                  type="password"
                  value={aiKey}
                  onChange={(e) => setAiKey(e.target.value)}
                  placeholder={
                    aiKeyConfigured
                      ? "Clave API ya guardada (escribe para reemplazar)"
                      : "Clave API (opcional, se cifra en Core)"
                  }
                  className="field-input"
                />
              </div>
            )}
            <div className="flex gap-3 pt-2">
              <button type="button" onClick={goBack} className="btn-secondary">
                ← Atrás
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  void saveAndNext("ai", {
                    mode: aiMode,
                    endpoint: aiEndpoint,
                    model: aiModel,
                    api_key: aiKey,
                  })
                }
                className="btn-primary flex-1"
              >
                {busy ? "Guardando..." : "Guardar y continuar →"}
              </button>
            </div>
          </div>
        )}

        {currentStep === "brands" && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold text-slate-900">
                Protocolos de conexión opcionales
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Elige cómo se conectan tus dispositivos inteligentes (sin importar la marca). Puedes
                omitir este paso y activarlos bajo demanda más adelante.
              </p>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {OPTIONAL_PROTOCOLS.map((proto) => {
                const active = selectedBrands.includes(proto.id);
                return (
                  <button
                    key={proto.id}
                    type="button"
                    onClick={() =>
                      setSelectedBrands((prev) =>
                        active ? prev.filter((b) => b !== proto.id) : [...prev, proto.id]
                      )
                    }
                    className={`rounded-2xl border p-3.5 text-left transition ${
                      active
                        ? "border-emerald-500 bg-emerald-50 text-emerald-950 ring-2 ring-emerald-500/20"
                        : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    <div className="text-sm font-semibold">{proto.label}</div>
                    <div className="mt-0.5 text-[11px] text-slate-500">{proto.desc}</div>
                  </button>
                );
              })}
            </div>
            <div className="flex flex-wrap gap-2.5 pt-2">
              <button type="button" onClick={goBack} className="btn-secondary">
                ← Atrás
              </button>
              <button
                disabled={busy}
                onClick={() => void saveAndNext("brands", { skipped: true, selected: [] })}
                className="btn-secondary flex-1"
              >
                Omitir por ahora
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  void saveAndNext("brands", {
                    skipped: selectedBrands.length === 0,
                    selected: selectedBrands,
                  })
                }
                className="btn-primary flex-1"
              >
                {busy ? "Guardando..." : "Guardar →"}
              </button>
            </div>
          </div>
        )}

        {currentStep === "review" && (
          <div className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold text-slate-900">Resumen y cierre del alta</h2>
              <p className="mt-1 text-xs text-slate-500">
                Revisa tus elecciones. Puedes regresar a cualquier paso antes de finalizar.
              </p>
            </div>
            <div className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50/80 p-4 text-sm">
              {[
                { step: "home", label: "Vivienda", value: `${homeName} · ${locale} · ${timezone}` },
                {
                  step: "network",
                  label: "Red y modo",
                  value: `${mode === "server" ? "Servidor" : "Panel / Kiosco"} · ${hostname}`,
                },
                {
                  step: "hardware",
                  label: "Perfil RAM",
                  value: hardware?.profile.label ?? "Detectado",
                },
                {
                  step: "homeassistant",
                  label: "Home Assistant",
                  value: haTokenConfigured ? `${haUrl} (token cifrado)` : haUrl || "Después",
                },
                { step: "ai", label: "IA", value: aiMode },
                {
                  step: "brands",
                  label: "Protocolos",
                  value: selectedBrands.length > 0 ? selectedBrands.join(", ") : "Omitidos por ahora",
                },
              ].map((row) => (
                <div
                  key={row.step}
                  className="flex items-center justify-between gap-3 border-b border-slate-200/80 pb-2 last:border-b-0 last:pb-0"
                >
                  <div className="min-w-0">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">
                      {row.label}
                    </div>
                    <div className="truncate text-slate-900">{row.value}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => selectStep(row.step)}
                    className="shrink-0 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-emerald-700 hover:bg-emerald-50"
                  >
                    Editar
                  </button>
                </div>
              ))}
            </div>
            <div className="flex gap-3 pt-2">
              <button type="button" onClick={goBack} className="btn-secondary">
                ← Atrás
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  void runAction(async () => {
                    await api.saveStep("review", { confirmed: true }, token);
                    await api.completeSetup(token);
                    setStatus((prev) => (prev ? { ...prev, setup_completed: true } : prev));
                  })
                }
                className="btn-primary flex-1"
              >
                {busy ? "Finalizando..." : "Finalizar configuración ✓"}
              </button>
            </div>
          </div>
        )}
      </div>

      <footer className="mt-7 text-center text-xs text-slate-600">
        OSVN INNOVA · Home AI OS · Local-first · Privado · Sin terminal
      </footer>
    </main>
  );
}
