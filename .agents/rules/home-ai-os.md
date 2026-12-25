# Home AI OS — Reglas de dominio del proyecto

Estas reglas complementan —y **nunca sobrescriben**— el contrato canónico de AI-DLC v11.4 definido en [`AGENTS.md`](../../AGENTS.md). No definen modelos concretos ni alteran el Light Tier Preflight, Exact Tier Match, presupuestos ni Completion Gate.

## 1. Lectura previa obligatoria
Antes de modificar código o arquitectura, leer únicamente los documentos relevantes para el Work Item:
- `ARCHITECTURE.md`
- `REQUIREMENTS.md`
- `ROADMAP.md`
- `SECURITY.md` (cuando aplique)
- `documentation/HomeAI-OS-Plan-Completo.md` (referencia maestra)

## 2. Desarrollo por etapas y seguridad física
- Trabajar únicamente en la etapa autorizada según `ROADMAP.md`.
- No vincular dispositivos domésticos reales durante el desarrollo inicial; usar simuladores/mocks hasta las etapas de integración física/piloto.
- **No modificar discos físicos ni particiones** (especialmente la Lenovo Yoga 370) sin autorización explícita del usuario.
- No ejecutar cambios de sistema (`sudo`), instalaciones globales o despliegues sin autorización explícita.

## 3. Secretos, privacidad e ISO limpia
- Prohibido versionar secretos, contraseñas, tokens, claves API, certificados privados, archivos `.env` reales o datos de viviendas.
- Prohibido fijar URLs de proveedores externos de IA o credenciales dentro del código; todo proveedor/endpoint/clave debe ser configurable desde UI/administración.
- **Nunca descargar ni empaquetar modelos LLM dentro de la ISO** (`models/` permanece vacío en Git y en compilaciones de ISO).
- No enviar datos domésticos a servicios en la nube sin autorización explícita del usuario.

## 4. Arquitectura, recursos y prioridad domótica
- Respetar el perfil base de **8 GB de RAM** y **128 GB SSD**; objetivo de presupuesto inicial de IA:
  `B = max(0, min(0.45 * R, R - S - M))`, con `M = max(2 GB, 0.25 * R)`.
- Nunca usar swap sostenida como solución de capacidad.
- La domótica local (Home Assistant, MQTT, Node-RED) tiene prioridad sobre la IA; ante falta de memoria, descargar el modelo de RAM manteniendo la domótica operativa.
- **Nunca exponer el socket de Docker (`/var/run/docker.sock`) al frontend** ni permitir que modelos de lenguaje accedan directamente a Docker, terminal o credenciales.
- Toda acción sobre dispositivos debe pasar por el motor seguro de acciones con validación de usuario, entidad, parámetros, confirmaciones sensibles y verificación de resultado real.

## 5. Pruebas, seguimiento y evidencia
- Respetar los presupuestos de validación de AI-DLC (`.aidlc/Rules/common/validation-budget.md`) y el Completion Gate (`.aidlc/Rules/common/completion-gate.md`).
- No marcar una etapa como terminada sin evidencia verificable.
- Al cerrar cada etapa/Work Item relevante, actualizar en un solo bloque:
  - `PROGRESS.md` (estado, responsable, evidencia, incidencias, fecha)
  - `CHANGELOG.md` (cuando corresponda a cambios de versión)
  - `aidlc-docs/` (`work-items/WI-###.md`, `aidlc-state.md`, `audit.md` y `developer-handoff.md` si cambia un hecho transversal).
