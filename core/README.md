# Home AI Core (`v0.2.0` — Etapa 04)

API autenticada en **FastAPI + SQLite** que centraliza:
- Migraciones SQLite idempotentes (`schema_migrations`).
- Bootstrap seguro de primer `administrador` con código temporal de un solo uso (`pairing.code`, eliminado al finalizar).
- Autenticación por sesión opaca (hash SHA-256 en DB), contraseñas con `scrypt` y RBAC (`usuario`, `administrador`, `tecnico`).
- Almacén de secretos cifrados en reposo con **Fernet** (`cryptography`); la API nunca devuelve valores en texto plano.
- Registro de servicios y **agente privilegiado** (`core/agent/`) con lista blanca estricta (`service.list`, `service.status`, `service.restart`, `system.health`). **Ni el frontend ni `homeai-core` montan `/var/run/docker.sock`.**
- Adaptadores de integración con modo degradado limpio para Home Assistant, Mosquitto (MQTT) y Ollama (opcional, vacío).
- Registro de auditoría (`audit_log`) con redacción automática de claves sensibles.
- Documentación OpenAPI automática en `/docs` y `/openapi.json`.

## Ejecución local de desarrollo

```bash
python3 -m venv core/.venv
source core/.venv/bin/activate
pip install -r core/requirements.txt

HOMEAI_DATA_DIR=.runtime/core \
  uvicorn app.main:app --app-dir core --host 127.0.0.1 --port 8000 --reload
```

En el primer arranque se genera un código de vinculación en `.runtime/core/pairing.code` (permisos `0600`) para invocar `POST /api/v1/auth/bootstrap`.
