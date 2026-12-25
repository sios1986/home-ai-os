# Home AI OS

Equipo físico comercial de domótica e inteligencia artificial instalable mediante una única ISO reutilizable basada en **Debian 13 (`amd64`)**.

- **Versión actual:** `0.0.1` (Etapa 01 — Entorno de desarrollo)
- **Plan maestro:** [`documentation/HomeAI-OS-Plan-Completo.md`](documentation/HomeAI-OS-Plan-Completo.md)
- **Metodología de desarrollo:** **AI-DLC v11.4** ([`AGENTS.md`](AGENTS.md), `.aidlc/`, `.agents/`, `aidlc-docs/`)
- **Reglas de dominio del proyecto:** [`.agents/rules/home-ai-os.md`](.agents/rules/home-ai-os.md)

## Principios clave
- Instalación base sin Internet con servicios esenciales, **sin modelos LLM descargados**, cuentas, contraseñas ni tokens precargados.
- Perfil mínimo objetivo: **8 GB RAM / 128 GB SSD**; recomendado: **16 GB RAM**; Ethernet preferente.
- La domótica local sigue funcionando incluso sin Ollama y sin conexión a Internet.
- Operación cotidiana desde navegador (tablets, celulares, PC o panel táctil opcional).

## Estructura del repositorio
```text
.
├── .aidlc/               # Reglas y flujos de AI-DLC v11.4 (intactos)
├── .agents/              # Punteros AI-DLC + reglas Home AI OS (home-ai-os.md)
├── .cursor/rules/        # Espejo de reglas para compatibilidad con Cursor
├── .github/workflows/    # CI inicial
├── aidlc-docs/           # Trazabilidad durable entre sesiones y agentes (rastreada en Git)
├── documentation/        # Plan maestro y documentación técnica adicional
├── iso/                  # Construcción de ISO (Etapa 15)
├── installer/            # Scripts de instalación del sistema y helper dev-setup.sh
├── infrastructure/       # Docker Compose y perfiles (Etapa 03)
├── core/                 # Home AI Core — FastAPI + SQLite (Etapa 04)
├── intelligence/         # Router, intenciones, acciones, Model Manager, proveedores
├── hardware/             # Detección de recursos y perfiles 8/16/32/64 GB
├── integrations/         # Catálogo, HA, MQTT, Zigbee, Z-Wave, Matter, cámaras
├── frontend/             # Setup, dashboard y panel de administración
├── maintenance/          # Respaldos, restauración, actualizaciones y diagnóstico
├── security/             # Políticas y controles de seguridad
├── templates/            # Plantillas sin secretos (env.example)
├── models/               # Vacío en Git (nunca empaquetar modelos en la ISO)
├── tests/                # Pruebas unitarias, integración, hardware, rendimiento y seguridad
└── LICENSES/             # Avisos y licencias de terceros
```

## Preparación del equipo de desarrollo (Pop!\_OS / Ubuntu 24.04)
1. Diagnóstico solo lectura:
   ```bash
   ./installer/dev-setup.sh --check
   ```
2. Instalar Docker Engine + Compose plugin + `python3-pip` + `python3-venv`:
   ```bash
   sudo ./installer/dev-setup.sh
   ```
   (Opcional: agrega `--with-kvm` para instalar QEMU/KVM/libvirt/virt-manager.)
3. Verificar estructura y pruebas unitarias:
   ```bash
   python3 -m unittest discover -s tests/unit -v
   ```

## ISO de Debian 13 para el equipo de pruebas
Descarga **Debian 13 ("Trixie") — `amd64` — `netinst`** desde:
- https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/
- Archivo: `debian-13.x.x-amd64-netinst.iso` + `SHA256SUMS` + `SHA256SUMS.sign`
- Verifica integridad con:
  ```bash
  sha256sum -c --ignore-missing SHA256SUMS
  ```

## Documentación de referencia
- [`ARCHITECTURE.md`](ARCHITECTURE.md)
- [`REQUIREMENTS.md`](REQUIREMENTS.md)
- [`ROADMAP.md`](ROADMAP.md)
- [`SECURITY.md`](SECURITY.md)
- [`TESTING.md`](TESTING.md)
- [`PROGRESS.md`](PROGRESS.md)
- [`CHANGELOG.md`](CHANGELOG.md)
