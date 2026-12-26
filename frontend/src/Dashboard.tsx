import { useCallback, useEffect, useMemo, useState } from "react";
import { api, AssistantResponse, AuthUser, DomoticsEntity } from "./api";
import { Lang, TEXT } from "./i18n";

const LOGO_URL = "./osvn-innova-logo.png";

type TabId = "home" | "chat" | "cameras" | "admin";

interface ChatEntry {
  id: number;
  role: "user" | "assistant";
  text: string;
  confirmationToken?: string;
}

interface Props {
  initialLang: Lang;
  onGlobalLangChange: (lang: Lang) => void;
}

export function Dashboard({ initialLang, onGlobalLangChange }: Props) {
  const [lang, setLang] = useState<Lang>(initialLang);
  const [dark, setDark] = useState(false);
  const [kiosk, setKiosk] = useState(false);
  const [token, setToken] = useState("");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<TabId>("home");

  // Live entities & chat
  const [entities, setEntities] = useState<DomoticsEntity[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [pendingConfirm, setPendingConfirm] = useState<AssistantResponse | null>(null);

  // Admin panel data
  const [metrics, setMetrics] = useState<{
    memory: { total_gib: number; available_gib: number; used_gib: number; swap_used_gib: number };
    pressure: { level: string; recommended_action: string; budget: { ai_budget_gib: number; safety_margin_gib: number } };
  } | null>(null);
  const [modelsInfo, setModelsInfo] = useState<{
    ollama: { status: string; reachable: boolean };
    active_model: string | null;
    installed: unknown[];
  } | null>(null);
  const [providersInfo, setProvidersInfo] = useState<{
    allow_cloud_data: boolean;
    providers: { id: string; name: string; adapter: string; enabled: boolean }[];
  } | null>(null);
  const [catalogItems, setCatalogItems] = useState<
    { id: string; kind: string; display_name: string; enabled: boolean; local_control: boolean }[]
  >([]);
  const [auditRows, setAuditRows] = useState<
    { id: number; actor_role: string; action: string; target: string; result: string; created_at: string }[]
  >([]);

  const t = TEXT[lang];
  const isPrivileged = user?.role === "administrador" || user?.role === "tecnico";

  useEffect(() => {
    setLang(initialLang);
  }, [initialLang]);

  useEffect(() => {
    document.body.classList.toggle("theme-dark", dark);
    return () => document.body.classList.remove("theme-dark");
  }, [dark]);

  const refreshEntities = useCallback(async (tk: string) => {
    const data = await api.getEntities(tk);
    setEntities(data);
  }, []);

  const refreshAdmin = useCallback(async (tk: string) => {
    const [m, mo, pr, cat, au] = await Promise.all([
      api.getHardwareMetrics(tk),
      api.getModelsStatus(tk),
      api.getProviders(tk),
      api.getCatalogIntegrations(tk),
      api.getAuditLogs(tk),
    ]);
    setMetrics(m);
    setModelsInfo(mo);
    setProvidersInfo(pr);
    setCatalogItems(cat);
    setAuditRows(au);
  }, []);

  useEffect(() => {
    if (!token) return;
    void refreshEntities(token).catch(() => undefined);
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        void refreshEntities(token).catch(() => undefined);
        if (tab === "admin" && isPrivileged) {
          void api.getHardwareMetrics(token).then(setMetrics).catch(() => undefined);
        }
      }
    }, 5000);
    return () => window.clearInterval(id);
  }, [token, tab, isPrivileged, refreshEntities]);

  useEffect(() => {
    if (token && tab === "admin" && isPrivileged) {
      void refreshAdmin(token).catch((e) => setError(e instanceof Error ? e.message : "Error"));
    }
  }, [token, tab, isPrivileged, refreshAdmin]);

  const switchGlobalLang = async (next: Lang) => {
    setLang(next);
    onGlobalLangChange(next);
    if (token && user?.role === "administrador") {
      try {
        await api.setGlobalLanguage(next, token);
        setNotice(TEXT[next].langSaved);
        window.setTimeout(() => setNotice(""), 2500);
      } catch {
        // non-blocking UI preference update
      }
    }
  };

  const toggleKiosk = async () => {
    const next = !kiosk;
    setKiosk(next);
    try {
      if (next && document.documentElement.requestFullscreen) {
        await document.documentElement.requestFullscreen();
      } else if (!next && document.fullscreenElement) {
        await document.exitFullscreen();
      }
    } catch {
      // fullscreen may be blocked in embedded webviews
    }
  };

  const groupedRooms = useMemo(() => {
    const groups: Record<string, DomoticsEntity[]> = {};
    for (const ent of entities) {
      if (ent.domain === "scene") continue;
      const key = ent.room || "other";
      groups[key] = groups[key] || [];
      groups[key].push(ent);
    }
    return groups;
  }, [entities]);

  const scenes = useMemo(() => entities.filter((e) => e.domain === "scene"), [entities]);

  const handleCardAction = async (entity: DomoticsEntity) => {
    setError("");
    let service = "turn_on";
    if (entity.domain === "scene") service = "turn_on";
    else if (entity.domain === "lock") service = entity.state === "locked" ? "unlock" : "lock";
    else service = entity.state === "on" ? "turn_off" : "turn_on";

    try {
      const res = await api.runEntityAction(entity.entity_id, service, lang, token);
      if (res.status === "requires_confirmation" && res.confirmation_token) {
        setPendingConfirm(res);
        setTab("chat");
        setMessages((prev) => [
          ...prev,
          { id: Date.now(), role: "assistant", text: res.message, confirmationToken: res.confirmation_token },
        ]);
      } else {
        setNotice(res.message);
        window.setTimeout(() => setNotice(""), 3000);
        await refreshEntities(token);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
    }
  };

  const handleChatSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const prompt = chatInput.trim();
    if (!prompt) return;
    setChatInput("");
    setMessages((prev) => [...prev, { id: Date.now(), role: "user", text: prompt }]);
    setBusy(true);
    try {
      const res = await api.sendAssistantMessage(prompt, lang, token);
      if (res.status === "requires_confirmation" && res.confirmation_token) {
        setPendingConfirm(res);
      }
      setMessages((prev) => [
        ...prev,
        { id: Date.now() + 1, role: "assistant", text: res.message, confirmationToken: res.confirmation_token },
      ]);
      await refreshEntities(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async (cToken: string, approve: boolean) => {
    setBusy(true);
    try {
      const res = await api.confirmAssistantAction(cToken, approve, lang, token);
      setPendingConfirm(null);
      setMessages((prev) => [...prev, { id: Date.now(), role: "assistant", text: res.message }]);
      await refreshEntities(token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setBusy(false);
    }
  };

  const entityName = (e: DomoticsEntity) => (lang === "en" ? e.name_en : e.name_es);
  const stateLabel = (s: string) => t[s] || s;

  if (!token) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-10">
        <div className="mb-7 flex flex-col items-center text-center">
          <div className="mb-5 rounded-2xl bg-white/75 px-4 py-2 backdrop-blur">
            <img src={LOGO_URL} alt="OSVN INNOVA" className="h-9 w-auto object-contain" />
          </div>
          <span className="mb-3 inline-flex items-center gap-2 rounded-full border border-emerald-600/20 bg-emerald-50 px-3 py-1 text-[11px] font-medium uppercase tracking-[0.16em] text-emerald-700">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            {t.brandBadge}
          </span>
          <h1 className="text-3xl font-semibold tracking-tight">{t.signInTitle}</h1>
          <p className="mt-1.5 text-sm text-slate-500">{t.signInSubtitle}</p>
        </div>

        <form
          className="glass-card space-y-4 p-6"
          onSubmit={(e) => {
            e.preventDefault();
            setError("");
            setBusy(true);
            void api
              .login(username, password)
              .then((r) => {
                setToken(r.access_token);
                setUser(r.user);
              })
              .catch((err) => setError(err instanceof Error ? err.message : "Error"))
              .finally(() => setBusy(false));
          }}
        >
          {error && (
            <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}
          <div>
            <label className="mb-1.5 block text-xs font-medium">{t.username}</label>
            <input required value={username} onChange={(e) => setUsername(e.target.value)} className="field-input" />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium">{t.password}</label>
            <input required type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="field-input" />
          </div>
          <button disabled={busy} className="btn-primary w-full">
            {busy ? t.checking : t.enter}
          </button>
        </form>
        <footer className="mt-6 text-center text-xs text-slate-500">{t.footer}</footer>
      </main>
    );
  }

  return (
    <div className={`mx-auto min-h-screen px-4 py-5 ${kiosk ? "max-w-7xl" : "max-w-6xl"}`}>
      <header className="glass-card mb-5 flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className={`rounded-xl px-2.5 py-1 ${dark ? "bg-white/95" : ""}`}>
            <img src={LOGO_URL} alt="OSVN INNOVA" className="h-7 w-auto object-contain" />
          </div>
          <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
            {t.liveSync}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-300/70 bg-white/70 p-0.5 text-xs">
            {(["es", "en"] as const).map((code) => (
              <button
                key={code}
                type="button"
                aria-label={`Language ${code.toUpperCase()}`}
                onClick={() => void switchGlobalLang(code)}
                className={`rounded-lg px-2.5 py-1 font-semibold uppercase transition ${
                  lang === code ? "bg-emerald-600 text-white" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {code}
              </button>
            ))}
          </div>
          <button type="button" onClick={() => setDark((d) => !d)} className="btn-secondary min-h-[38px] px-3 text-xs">
            {dark ? t.lightMode : t.darkMode}
          </button>
          <button type="button" onClick={() => void toggleKiosk()} className="btn-secondary min-h-[38px] px-3 text-xs">
            {kiosk ? t.kioskOn : t.kioskOff}
          </button>
          <button
            type="button"
            onClick={() => {
              void api.logout(token).catch(() => undefined);
              setToken("");
              setUser(null);
            }}
            className="btn-secondary min-h-[38px] px-3 text-xs"
          >
            {t.logout}
          </button>
        </div>
      </header>

      <nav className="mb-5 flex flex-wrap gap-2" aria-label="Dashboard sections">
        {(
          [
            { id: "home", label: t.tabHome },
            { id: "chat", label: t.tabChat },
            { id: "cameras", label: t.tabCameras },
            ...(isPrivileged ? [{ id: "admin", label: t.tabAdmin }] : []),
          ] as { id: TabId; label: string }[]
        ).map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={`min-h-[44px] rounded-2xl px-4 text-sm font-semibold transition ${
              tab === item.id
                ? "bg-gradient-to-r from-emerald-600 to-sky-600 text-white shadow-md"
                : dark
                ? "border border-white/10 bg-slate-900/70 text-slate-300"
                : "border border-slate-300/70 bg-white/75 text-slate-700 hover:bg-white"
            }`}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {error && (
        <div className="mb-4 rounded-2xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="mb-4 rounded-2xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      {tab === "home" && (
        <div className="space-y-6">
          <section className="glass-card p-5">
            <h2 className="mb-3 text-base font-semibold">{t.scenesTitle}</h2>
            <div className="flex flex-wrap gap-2.5">
              {scenes.map((sc) => (
                <button
                  key={sc.entity_id}
                  type="button"
                  onClick={() => void handleCardAction(sc)}
                  className="btn-secondary"
                >
                  {entityName(sc)}
                </button>
              ))}
              <button
                type="button"
                onClick={() =>
                  void api
                    .sendAssistantMessage(lang === "en" ? "Turn off all lights" : "Apaga todo", lang, token)
                    .then((res) => {
                      if (res.confirmation_token) {
                        setPendingConfirm(res);
                        setTab("chat");
                        setMessages((p) => [
                          ...p,
                          { id: Date.now(), role: "assistant", text: res.message, confirmationToken: res.confirmation_token },
                        ]);
                      }
                    })
                }
                className="min-h-[46px] rounded-2xl border border-amber-400/50 bg-amber-50 px-4 text-sm font-medium text-amber-800"
              >
                {t.allLightsOff}
              </button>
            </div>
          </section>

          <section>
            <h2 className="mb-3 text-base font-semibold">{t.roomsTitle}</h2>
            <div className={`grid gap-4 ${kiosk ? "md:grid-cols-3" : "sm:grid-cols-2 lg:grid-cols-3"}`}>
              {Object.entries(groupedRooms).map(([roomKey, roomEntities]) => (
                <div key={roomKey} className="glass-card space-y-3 p-5">
                  <h3 className="text-sm font-semibold uppercase tracking-wider text-emerald-700">
                    {t[`room_${roomKey}`] || roomKey}
                  </h3>
                  {roomEntities.map((ent) => (
                    <div
                      key={ent.entity_id}
                      className={`flex items-center justify-between gap-3 rounded-2xl border p-3 ${
                        dark ? "border-white/10 bg-slate-950/60" : "border-slate-200 bg-white/80"
                      }`}
                    >
                      <div>
                        <div className="text-sm font-medium">{entityName(ent)}</div>
                        <div className="text-xs text-slate-500">{stateLabel(ent.state)}</div>
                      </div>
                      {ent.domain !== "sensor" && (
                        <button
                          type="button"
                          onClick={() => void handleCardAction(ent)}
                          className={`min-h-[44px] rounded-xl px-3.5 text-xs font-semibold transition ${
                            ent.state === "on" || ent.state === "unlocked"
                              ? "bg-emerald-600 text-white"
                              : "bg-slate-200 text-slate-800 hover:bg-slate-300"
                          }`}
                        >
                          {ent.domain === "lock"
                            ? ent.state === "locked"
                              ? t.unlock
                              : t.lock
                            : ent.state === "on"
                            ? t.turnOff
                            : t.turnOn}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === "chat" && (
        <section className="glass-card mx-auto max-w-2xl p-5 sm:p-6">
          <h2 className="text-lg font-semibold">{t.chatTitle}</h2>
          <p className="mt-0.5 text-xs text-slate-500">{t.chatSubtitle}</p>

          <div className="my-4 max-h-96 space-y-2.5 overflow-y-auto pr-1">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-2xl px-4 py-3 text-sm ${
                  m.role === "user"
                    ? "ml-auto max-w-[85%] bg-emerald-600 text-white"
                    : dark
                    ? "mr-auto max-w-[90%] border border-white/10 bg-slate-950/70"
                    : "mr-auto max-w-[90%] border border-slate-200 bg-white"
                }`}
              >
                <p>{m.text}</p>
              </div>
            ))}
          </div>

          {pendingConfirm?.confirmation_token && (
            <div className="mb-4 rounded-2xl border border-amber-400/50 bg-amber-50 p-4 text-sm text-amber-950">
              <div className="font-semibold">{t.confirmTitle}</div>
              <p className="mt-1 text-xs">{pendingConfirm.message}</p>
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleConfirm(pendingConfirm.confirmation_token!, true)}
                  className="btn-primary flex-1"
                >
                  {t.confirmBtn}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleConfirm(pendingConfirm.confirmation_token!, false)}
                  className="btn-secondary flex-1"
                >
                  {t.cancelBtn}
                </button>
              </div>
            </div>
          )}

          <form onSubmit={(e) => void handleChatSend(e)} className="flex gap-2">
            <input
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              placeholder={t.chatPlaceholder}
              className="field-input flex-1"
            />
            <button disabled={busy} className="btn-primary shrink-0">
              {t.send}
            </button>
          </form>
        </section>
      )}

      {tab === "cameras" && (
        <section className="glass-card p-6">
          <h2 className="text-lg font-semibold">{t.camerasTitle}</h2>
          <p className="mt-1 text-sm text-slate-500">{t.camerasSubtitle}</p>
          <div className="mt-5 rounded-2xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
            {t.camerasEmpty}
          </div>
        </section>
      )}

      {tab === "admin" && isPrivileged && (
        <div className="grid gap-4 md:grid-cols-2">
          <section className="glass-card p-5">
            <h2 className="mb-2 text-base font-semibold">{t.hwTitle}</h2>
            {metrics && (
              <div className="space-y-1 text-sm">
                <p>RAM: {metrics.memory.used_gib} / {metrics.memory.total_gib} GiB (avail {metrics.memory.available_gib} GiB)</p>
                <p>Swap: {metrics.memory.swap_used_gib} GiB</p>
                <p>AI Budget (B): {metrics.pressure.budget.ai_budget_gib} GiB (M: {metrics.pressure.budget.safety_margin_gib} GiB)</p>
                <p className="text-emerald-700 font-medium">{metrics.pressure.level} → {metrics.pressure.recommended_action}</p>
              </div>
            )}
          </section>

          <section className="glass-card p-5">
            <h2 className="mb-2 text-base font-semibold">{t.linksTitle}</h2>
            <div className="flex flex-col gap-2">
              <a href="/" className="btn-primary flex items-center justify-center">{t.openHA}</a>
              <a href="/nodered/" className="btn-secondary flex items-center justify-center">{t.openNodeRed}</a>
              <a href="/setup/" className="btn-secondary flex items-center justify-center">{t.openSetup}</a>
            </div>
          </section>

          <section className="glass-card p-5">
            <h2 className="mb-2 text-base font-semibold">{t.modelsTitle}</h2>
            <p className="text-sm">Ollama: {modelsInfo?.ollama.status ?? "..."}</p>
            <p className="text-sm">Active: {modelsInfo?.active_model ?? "none"}</p>
          </section>

          <section className="glass-card p-5">
            <h2 className="mb-2 text-base font-semibold">{t.providersTitle}</h2>
            <p className="text-sm">
              {t.cloudAllowed}: <strong>{providersInfo?.allow_cloud_data ? t.allowed : t.blocked}</strong>
            </p>
            <p className="text-xs text-slate-500 mt-1">{providersInfo?.providers.length ?? 0} configured</p>
          </section>

          <section className="glass-card p-5">
            <h2 className="mb-2 text-base font-semibold">{t.integrationsTitle}</h2>
            <p className="text-sm">
              {catalogItems.filter((i) => i.enabled).length} / {catalogItems.length} enabled
            </p>
          </section>

          <section className="glass-card p-5">
            <h2 className="mb-2 text-base font-semibold">{t.auditTitle}</h2>
            <div className="max-h-48 space-y-1 overflow-y-auto text-xs font-mono">
              {auditRows.map((ev) => (
                <div key={ev.id} className="truncate">
                  [{ev.result}] {ev.actor_role} · {ev.action} → {ev.target}
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      <footer className="mt-7 text-center text-xs text-slate-500">{t.footer}</footer>
    </div>
  );
}
