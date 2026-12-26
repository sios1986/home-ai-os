# Hoja de ruta — Home AI OS

Cronograma objetivo: 24 semanas (sujeto a disponibilidad y evidencia de pruebas). Primer hito relevante: **v0.1.0**.

| Etapa | Nombre | Versión | Semanas | Entregable / Aceptación | Estado |
|---|---|---|---|---|---|
| 01 | Entorno de desarrollo | `0.0.1` | 1 | Repositorio reproducible, AI-DLC v11.4, docs base, CI, script dev | Host dev listo (ISO diferida) |
| 02 | Sistema base | `0.0.2` | 1–2 | Debian 13 minimal estable con red y perfil 8 GB | Scripts listos (pendiente prueba en equipo físico) |
| 03 | Infraestructura Docker | `0.1.0` | 2–3 | Instalador único con HA, Mosquitto, Node-RED, Caddy y Ollama vacío | Completado (hito `v0.1.0` verificado en vivo) |
| 04 | Home AI Core | `0.2.0` | 3–5 | API FastAPI autenticada + SQLite + agente privilegiado + OpenAPI | Completado (verificado en vivo con Docker y Caddy) |
| 05 | Hardware y recursos | `0.2.1` | 5–6 | Detección, métricas y perfiles 8/16/32/64 GB | Completado (34/34 tests OK; verificado en vivo en Docker + Caddy) |
| 06 | Asistente inicial | `0.3.0` | 6–7 | Configuración completa desde celular sin terminal | Completado (37/37 tests OK, `dist/` OK, verificado en vivo `/setup/`) |
| 07 | Model Manager | `0.4.0` | 7–9 | Selección segura, descarga, benchmark, reversión en 8 GB | Completado (42/42 tests OK; verificado en vivo en Docker + Caddy) |
| 08 | IA externa | `0.4.1` | 9–10 | Proveedores configurables desde navegador, fallback y privacidad | Completado (46/46 tests OK; verificado en vivo en Docker + Caddy `0.4.2`) |
| 09 | Conversación y acciones | `0.4.2` | 10–12 | Acciones correctas y autorizadas sin inventar resultados | Completado (49/49 tests OK, bilingüe `es`/`en`; verificado en vivo en Docker + Caddy) |
| 10 | Integraciones | `0.5.0` | 12–14 | Catálogo modular bajo demanda sin afectar otros servicios | Completado (53/53 tests OK; verificado en vivo en Docker + Caddy) |
| 11 | Dashboard y tablets | `0.6.0` | 13–15 | Control simulado desde celular, tablet y PC | Completado (55/55 tests OK, `dist/` OK; verificado en vivo `/dashboard/`; pulido visual futuro) |
| 12 | Voz | `0.6.1` | 15–16 | STT/TTS local opcional sin saturar el equipo | Completado (58/58 tests OK; verificado en vivo en Docker + Caddy) |
| 13 | Seguridad y recuperación | `0.7.0` | 15–17 | Secretos únicos, cifrado, respaldos, restauración y pruebas auth | Completado (62/62 tests OK; verificado en vivo en Docker + Caddy) |
| 14 | Actualizaciones | `0.8.0` | 17–18 | Manifiestos firmados, actualización y reversión comprobada | Completado (67/67 tests OK; verificado en vivo en Docker + Caddy) |
| 15 | Construcción ISO | `0.9.0` | 18–20 | ISO instalable offline, SHA256, firma, SBOM y licencias | Pendiente |
| 16 | Piloto y comercialización | `1.0.0` | 20–24 | Piloto en Yoga 370 y otra vivienda, evidencia y normativa | Pendiente |
