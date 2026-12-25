# Arquitectura técnica — Home AI OS

Referencia base derivada de [`documentation/HomeAI-OS-Plan-Completo.md`](documentation/HomeAI-OS-Plan-Completo.md).

## Diagrama general
```mermaid
flowchart TD
    C["Celular / Tablet / PC / Panel táctil / Voz"] --> P["HTTPS / Caddy"]
    P --> UI["Setup / Dashboard / Administración (React + TS + Tailwind)"]
    UI --> CORE["Home AI Core (FastAPI + SQLite)"]
    CORE --> DOM["Domótica: Home Assistant, MQTT, Node-RED, Adaptadores"]
    CORE --> IA["Inteligencia: Router / Intenciones / Ollama / IA externa / Model Manager"]
    DOM --> ACT["Motor seguro de acciones"]
    IA --> ACT
    ACT --> DEV["Wi-Fi / LAN / Zigbee / Thread / Matter / Z-Wave / BLE / ONVIF / RTSP"]
    DEV --> OS["Docker Compose / Debian 13 amd64 / Hardware"]
```

## Componentes principales
- **Edge / Proxy:** Caddy (HTTPS, proxy reverso), Avahi (descubrimiento mDNS local), NetworkManager (red), systemd (arranque).
- **Frontend:** React + TypeScript + Tailwind (asistente inicial, dashboard responsive, panel de administración, perfiles tablet/kiosco/PWA).
- **Home AI Core:** Python / FastAPI + SQLite con migraciones, autenticación, roles (`usuario`, `administrador`, `técnico`), gestión de secretos y registro de servicios.
- **Agente privilegiado:** ejecuta únicamente operaciones permitidas; el socket de Docker **nunca** se expone al frontend.
- **Domótica:** Home Assistant, Mosquitto autenticado (MQTT), Node-RED. Protocolos opcionales bajo demanda según hardware: Zigbee2MQTT, Z-Wave JS UI, Matter Server, OpenThread Border Router.
- **Inteligencia:**
  1. Motor de intenciones determinista (primera línea para comandos directos).
  2. Ollama local (instalado vacío; modelos descargados/importados bajo demanda).
  3. Proveedores externos opcionales mediante adaptadores configurables desde la UI.
  4. **Motor seguro de acciones:** único punto autorizado para invocar Home Assistant; valida usuario, entidad, parámetros, confirmaciones sensibles y verifica el resultado antes de responder.
- **Voz (Etapa 12):** Whisper ligero (STT) y Piper (TTS) opcionales.
- **Monitoreo / Administración (bajo demanda):** Grafana/Prometheus y Portainer CE restringidos.
- **Entorno gráfico opcional:** XFCE/Chromium para perfil kiosco/panel táctil.

## Rutas en el sistema instalado (Debian 13)
Separación estricta entre ejecutables y datos persistentes:

| Ruta | Uso |
|---|---|
| `/opt/homeai` | Aplicaciones y versiones ejecutables |
| `/etc/homeai` | Configuración del sistema |
| `/var/lib/homeai` | Datos persistentes, SQLite, modelos y secretos protegidos |
| `/var/backups/homeai` | Respaldos locales |
| `/var/log/homeai` | Registros y diagnóstico |
