# Estrategia de pruebas — Home AI OS

Alineada con los presupuestos de AI-DLC v11.4 ([`validation-budget.md`](.aidlc/Rules/common/validation-budget.md), [`evidence-budget.md`](.aidlc/Rules/common/evidence-budget.md) y [`completion-gate.md`](.aidlc/Rules/common/completion-gate.md)).

## Capas de prueba (`tests/`)
- `tests/unit/` — validaciones rápidas y deterministas (estructura del repositorio, lógica pura, reglas de presupuesto, validación de URLs/permisos).
- `tests/integration/` — servicios Docker, Core FastAPI + SQLite, MQTT, Home Assistant simulado, Ollama y adaptadores.
- `tests/hardware/` — detección de recursos, sensores térmicos, perfil de 8 GB y pruebas en Yoga 370 (Etapa 16).
- `tests/performance/` — picos de RAM, CPU, presión de memoria, latencia de comandos y tokens/s.
- `tests/security/` — autorización, SSRF, ausencia de secretos en repo/ISO y aislamiento de Docker/modelos.

## Protocolo por etapa
1. Definir criterios de aceptación verificables en el Work Item (`aidlc-docs/work-items/WI-###.md`).
2. Ejecutar únicamente la validación proporcional al nivel (`MANUAL-FIRST`, `TARGETED` o `COMPREHENSIVE`).
3. Una vez en `PASS`, no repetir pruebas sin cambios relevantes de código o configuración.
4. No declarar `COMPLETE` si un criterio obligatorio sigue en `MANUAL_PENDING` o bloqueado.
5. Registrar evidencia en `aidlc-docs/work-items/WI-###.md` y en `PROGRESS.md`.

## Etapa 01 (`v0.0.1`)
```bash
bash -n installer/dev-setup.sh
./installer/dev-setup.sh --check
python3 -m unittest discover -s tests/unit -v
```
