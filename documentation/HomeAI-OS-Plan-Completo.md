# Home AI OS — Plan maestro
Versión de especificación 1.0 | 3 de diciembre de 2026

## 1. Objetivo y alcance
Desarrollar un equipo físico comercial de domótica e IA, instalable mediante una única ISO reutilizable. Debian 13 amd64 será la base integrada; el cliente no instalará Debian ni Docker por separado. La Yoga 370 será el prototipo. RAM mínima objetivo: 8 GB; recomendada: 16 GB; SSD mínimo propuesto: 128 GB. Ethernet preferente. El producto deberá funcionar como servidor sin pantalla o servidor con panel táctil opcional. Tablets Android, iPad, celulares y computadoras accederán mediante navegador.

La ISO incluirá los servicios esenciales para instalar sin Internet, pero ningún modelo LLM descargado, cuenta doméstica, contraseña, token o configuración particular. La descarga de modelos será posterior y opcional. La domótica local seguirá funcionando sin Ollama y sin Internet cuando los dispositivos lo permitan. Toda operación cotidiana se realizará desde la interfaz web, incluyendo URLs, endpoints, claves, modelos y servicios. Las integraciones que exijan autenticación propia podrán abrir su interfaz especializada.

## 2. Arquitectura técnica
```text
Celular / Tablet / PC / Panel táctil / Voz
                   |
            HTTPS / Caddy
                   |
      Setup / Dashboard / Administración
                   |
         Home AI Core (FastAPI)
          /                   \
 Domótica                  Inteligencia
 Home Assistant            Router / Intenciones
 MQTT / Node-RED           Ollama / IA externa
 Adaptadores               Model Manager
          \                   /
         Motor seguro de acciones
                   |
 Wi-Fi / LAN / Zigbee / Thread / Matter
 Z-Wave / Bluetooth / ONVIF / RTSP
                   |
 Docker Compose / Debian 13 / Hardware
```
El motor de acciones invoca Home Assistant mediante herramientas autorizadas; los modelos no acceden directamente a Docker, terminal ni credenciales. Core utiliza Python/FastAPI, SQLite con migraciones, React/TypeScript y Tailwind. Caddy proporciona proxy; Avahi, descubrimiento local; NetworkManager, red; systemd, arranque. XFCE/Chromium son opcionales. Grafana/Prometheus y Portainer CE quedan restringidos y bajo demanda. Whisper/Piper son candidatos para voz. Zigbee2MQTT, Z-Wave JS UI, Matter Server y OpenThread Border Router se activan según hardware y compatibilidad comprobada.

## 3. Flujo de instalación
```text
ISO firmada -> USB -> Confirmar disco (borrado explícito)
 -> Debian + paquetes + contenedores + aplicaciones
 -> Reinicio -> Identidad y secretos únicos
 -> DHCP / descubrimiento / código de vinculación
 -> Setup desde navegador -> Administrador y vivienda
 -> Detectar hardware -> IA automática / manual / posterior
 -> Integraciones opcionales -> Dashboard operativo
```
Acceso inicial mediante IP o nombre mDNS único, con alternativa de descubrimiento si .local falla. El asistente deberá proteger la vinculación inicial y cerrar el alta al finalizar. Si no hay Ethernet, prever configuración Wi-Fi local o mecanismo de recuperación. No se exige configurar marcas ni IA para finalizar.

## 4. IA adaptativa y configuración
Ollama se instala vacío. El registro propio de modelos se sincroniza mediante un mecanismo mantenido con el catálogo público; no se presupone una API estable para enumerar todo el catálogo remoto. Cada entrada incluye identificador, versión/digest cuando exista, cuantización, tamaño, memoria estimada, herramientas, idioma, licencia y resultados de pruebas. Qwen3 1.7B y 4B son candidatos iniciales, no dependencias fijas.

Presupuesto inicial de RAM: B = max(0, min(0.45R, R-S-M)), donde R es RAM física, S consumo de servicios esenciales bajo carga y M = max(2 GB, 25% de R). Considerar también VRAM, contexto, memoria temporal, CPU, temperatura y disco. Con 8 GB y 3 GB de servicios, el presupuesto inicial es 3 GB. Ajustar con mediciones reales; nunca usar swap sostenida como solución de capacidad.

```text
Detectar recursos -> Consultar registro -> Filtrar licencia y capacidad
 -> Ordenar candidatos -> Descargar -> Benchmark aislado
 -> ¿Apto? Sí: activar y supervisar
            No: candidato más ligero / motor de intenciones
```
Validar español, naturalidad, llamadas a herramientas, ambigüedad, permisos y estados reales usando dispositivos simulados. Limitar concurrencia a un modelo conversacional en 8 GB. Mantener el anterior en disco para reversión. Si falta memoria, descargar de RAM el modelo y mantener domótica. Nuevos modelos requieren evaluación y aprobación del administrador. Permitir importación offline.

Proveedores: Ollama interno/remoto, OpenAI, Gemini, Anthropic, Azure OpenAI, DeepSeek, Groq, Mistral, xAI, OpenRouter y API compatible con OpenAI mediante adaptadores. Configurar URL base, endpoint, autenticación (Bearer, Basic mediante proxy, cabeceras permitidas), clave, modelo, contexto, temperatura, tokens, timeout, prioridad, fallback y límites de consumo. Ollama local normalmente no requiere clave. No todos los proveedores comparten formato API; cambios incompatibles requieren actualizar adaptadores. Para servidores remotos, validar recursos en el servidor de inferencia o declarar capacidad desconocida.

Motor de intenciones primero; Ollama para conversación doméstica; nube opcional para consultas complejas. El motor de acciones valida usuario, entidad, parámetros y confirmaciones sensibles; verifica resultado antes de responder. No compartir datos domésticos con la nube sin autorización. Las claves se almacenan protegidas y no se muestran en logs.

## 5. Integraciones y administración
Catálogo inicial: Tuya/Smart Life (habitualmente nube), Sonoff/eWeLink (según modelo), Tapo (ONVIF/RTSP cuando compatible), Shelly, Philips Hue, Aqara, IKEA, Xiaomi, Alexa y Google Home. No vincular dispositivos reales durante el desarrollo inicial. Clasificar cada integración por modelo, protocolo, dependencia de Internet, requisitos y estado de validación. Zigbee y Thread requieren radios/controladores adecuados; Matter sobre Thread requiere Border Router e IPv6. Matter Server con Home Assistant Container necesita validación específica. Z-Wave debe respetar región y hardware.

Panel: sistema, hardware, red (DHCP/IP/DNS/Wi-Fi), Ollama, proveedores externos, modelos, dispositivos, integraciones, protocolos, Home Assistant (URL/token), MQTT (broker/puerto/TLS/credenciales), cámaras, voz, automatizaciones, tablets, usuarios, seguridad, servicios, respaldos, actualizaciones, diagnóstico y recuperación. Cambios: validar, probar conexión, respaldar, aplicar, verificar y revertir si falla. Cambios de red con reversión temporizada. Roles usuario, administrador y técnico; acceso técnico remoto desactivado por defecto.

## 6. Repositorio y persistencia
```text
home-ai-os/
  iso/                 build.sh, preseed.cfg, boot, branding
  installer/           install.sh, provision.sh, first-boot.sh, systemd
  infrastructure/      compose.yaml, perfiles ai/voice/protocols/monitoring/panel
  core/                api, auth, configuration, secrets, services, database
  intelligence/        router, intent-engine, action-engine, adaptive-engine,
                       model-manager, registry, benchmark, validator, providers
  hardware/            detector, resource-monitor, profiles
  integrations/        catalog, homeassistant, mqtt, zigbee, zwave, matter, cameras
  frontend/            setup, admin, dashboard, components, translations
  maintenance/         backup, restore, updates, rollback, diagnostics
  security/            politicas y controles
  tests/               unit, integration, hardware, performance, security
  documentation/       manuales y decisiones
  LICENSES/            avisos y licencias
  AGENTS.md, ARCHITECTURE.md, REQUIREMENTS.md, ROADMAP.md,
  SECURITY.md, TESTING.md, PROGRESS.md, CHANGELOG.md, VERSION
```
Rutas instaladas: /opt/homeai (aplicaciones), /etc/homeai (configuración), /var/lib/homeai (datos, modelos y secretos protegidos), /var/backups/homeai (respaldos), /var/log/homeai (diagnóstico). Separar datos de versiones ejecutables.

## 7. Etapas de implementación

### Etapa 01. Entorno de desarrollo
Versión 0.0.1 | Semanas 1 | Estado: pendiente

1. Crear repositorio Git y estructura.
2. preparar Cursor y reglas AGENTS.md.
3. instalar Git, Python, Node.js y Docker en entorno Linux de desarrollo.
4. crear VM Debian de 8 GB y otra de 16 GB.
5. definir versionado, CI y pruebas iniciales..

**Entregable y aceptación:** Repositorio reproducible; clonación y preparación exitosa.

### Etapa 02. Sistema base
Versión 0.0.2 | Semanas 1–2 | Estado: pendiente

1. Instalar Debian minimal.
2. fijar paquetes y repositorios.
3. configurar NetworkManager, DHCP, Avahi, idioma y zona horaria.
4. crear usuarios de servicio y directorios.
5. configurar firewall y systemd.
6. preparar perfil servidor y kiosco.
7. medir RAM y reinicios..

**Entregable y aceptación:** Base estable con red y 8 GB.

### Etapa 03. Infraestructura Docker
Versión 0.1.0 | Semanas 2–3 | Estado: pendiente

1. Automatizar Docker y Compose.
2. definir redes, volúmenes, imágenes fijadas y healthchecks.
3. desplegar Home Assistant, Mosquitto autenticado, Node-RED, Caddy y Ollama vacío.
4. preparar perfiles opcionales de monitoreo, protocolos y voz.
5. limitar recursos.
6. probar persistencia y reinicio..

**Entregable y aceptación:** Instalador único sobre Debian limpio.

### Etapa 04. Home AI Core
Versión 0.2.0 | Semanas 3–5 | Estado: pendiente

1. Crear FastAPI y SQLite con migraciones.
2. implementar autenticación, roles, sesiones, configuración y secretos.
3. registrar servicios.
4. crear agente privilegiado con operaciones permitidas, sin socket Docker abierto al frontend.
5. integrar Home Assistant, MQTT y Ollama.
6. auditar cambios.
7. documentar OpenAPI y pruebas..

**Entregable y aceptación:** API autenticada que administra servicios sin terminal.

### Etapa 05. Hardware y recursos
Versión 0.2.1 | Semanas 5–6 | Estado: pendiente

1. Detectar CPU, arquitectura, RAM, GPU, disco, red, USB y temperatura.
2. medir consumo base y picos.
3. asignar perfiles 8/16/32/64 GB.
4. calcular presupuesto.
5. supervisar presión de memoria y exponer métricas.
6. limitar IA sin afectar domótica..

**Entregable y aceptación:** Detección y perfiles verificados en distintas VM y hardware.

### Etapa 06. Asistente inicial
Versión 0.3.0 | Semanas 6–7 | Estado: pendiente

1. Crear frontend responsive.
2. implementar vinculación segura y primer administrador.
3. configurar vivienda, idioma, red y modo servidor/panel.
4. mostrar hardware.
5. integrar alta de Home Assistant.
6. permitir IA automática, manual o posterior.
7. omitir marcas.
8. guardar progreso y cerrar alta..

**Entregable y aceptación:** Configuración completa desde celular sin terminal.

### Etapa 07. Model Manager
Versión 0.4.0 | Semanas 7–9 | Estado: pendiente

1. Implementar adaptador Ollama y prueba de conexión.
2. consultar modelos instalados.
3. crear registro actualizable.
4. filtrar por licencia, idioma, herramientas y recursos.
5. descargar con progreso y cancelación.
6. ejecutar benchmark y pruebas simuladas.
7. activar, eliminar, importar y revertir modelos.
8. supervisar consumo..

**Entregable y aceptación:** Selección segura y funcionamiento estable en 8 GB.

### Etapa 08. IA externa
Versión 0.4.1 | Semanas 9–10 | Estado: pendiente

1. Definir contrato de proveedores.
2. implementar OpenAI, Gemini, Anthropic y API compatible.
3. permitir Ollama remoto y múltiples conexiones.
4. configurar URL, endpoint, claves, modelo y parámetros.
5. validar autenticación.
6. limitar consumo.
7. implementar fallback y privacidad..

**Entregable y aceptación:** Cambiar proveedor o clave desde navegador sin reinstalar.

### Etapa 09. Conversación y acciones
Versión 0.4.2 | Semanas 10–12 | Estado: pendiente

1. Integrar Assist.
2. crear router y herramientas de consulta/control de luces, sensores, interruptores y escenas.
3. resolver habitaciones y ambigüedad.
4. validar permisos y confirmaciones.
5. verificar resultados.
6. personalizar respuestas en español.
7. limitar contexto.
8. probar instrucciones maliciosas y dispositivos simulados..

**Entregable y aceptación:** Acciones correctas y autorizadas, sin inventar resultados.

### Etapa 10. Integraciones
Versión 0.5.0 | Semanas 12–14 | Estado: pendiente

1. Crear catálogo por fabricante y protocolo.
2. preparar Tuya, Smart Life, Sonoff, Tapo, Shelly, Hue, Aqara, Xiaomi, IKEA, Alexa y Google Home.
3. preparar Zigbee2MQTT, Z-Wave JS, Matter, Thread, Bluetooth y cámaras.
4. detectar controladores.
5. activar servicios bajo demanda.
6. documentar compatibilidad..

**Entregable y aceptación:** Agregar integraciones sin reinstalar ni afectar otras.

### Etapa 11. Dashboard y tablets
Versión 0.6.0 | Semanas 13–15 | Estado: pendiente

1. Diseñar identidad.
2. crear habitaciones, tarjetas, estados en tiempo real, escenas, chat y cámaras compatibles.
3. perfiles de tablet, kiosco y PWA.
4. roles.
5. panel avanzado.
6. enlaces a interfaces especializadas.
7. traducciones, temas y accesibilidad..

**Entregable y aceptación:** Control simulado desde celular, tablet y PC.

### Etapa 12. Voz
Versión 0.6.1 | Semanas 15–16 | Estado: pendiente

1. Capturar audio con permisos y HTTPS.
2. evaluar Whisper ligero.
3. integrar Piper.
4. seleccionar voz e idioma.
5. pulsar para hablar.
6. conectar STT, router y TTS.
7. preparar proveedores externos y futura palabra de activación.
8. medir recursos y definir retención..

**Entregable y aceptación:** Acción simulada por voz y respuesta audible sin saturar equipo.

### Etapa 13. Seguridad y recuperación
Versión 0.7.0 | Semanas 15–17 | Estado: pendiente

1. Generar identidad y secretos únicos.
2. cifrar credenciales.
3. configurar TLS, firewall, sesiones y rate limits.
4. validar URLs contra SSRF y cabeceras.
5. auditar acciones.
6. respaldar SQLite, Home Assistant y Node-RED consistentemente.
7. exportar cifrado.
8. restaurar, restablecer fábrica y revertir red.
9. revisar vulnerabilidades y ausencia de secretos en ISO..

**Entregable y aceptación:** Restauración en otro equipo y pruebas de autorización exitosas.

### Etapa 14. Actualizaciones
Versión 0.8.0 | Semanas 17–18 | Estado: pendiente

1. Crear manifiestos firmados, canales estable/beta y notas.
2. validar espacio y compatibilidad.
3. respaldar antes de actualizar.
4. migrar datos.
5. ejecutar healthchecks.
6. revertir aplicaciones y configuraciones.
7. definir recuperación del SO.
8. actualizar catálogos y adaptadores independientemente.
9. programar mantenimiento..

**Entregable y aceptación:** Actualizar y recuperar versión anterior de forma comprobada.

### Etapa 15. Construcción ISO
Versión 0.9.0 | Semanas 18–20 | Estado: pendiente

1. Verificar Debian base.
2. crear Preseed y scripts.
3. confirmar disco antes de particionar.
4. preparar UEFI y evaluar Secure Boot.
5. empaquetar paquetes y contenedores esenciales, aplicaciones, plantillas y catálogo sin modelos.
6. generar primer arranque y branding.
7. construir ISO.
8. producir SHA256, firma, manifiesto, SBOM y licencias.
9. probar en VM online y offline..

**Entregable y aceptación:** ISO instalable sin descargas esenciales ni configuración manual técnica.

### Etapa 16. Piloto y comercialización
Versión 1.0.0 | Semanas 20–24 | Estado: pendiente

1. Respaldar Yoga 370.
2. instalar ISO desde USB.
3. verificar pantalla táctil, red, tapa, temperatura y reinicios.
4. configurar desde celular.
5. evaluar modelo local.
6. probar pérdida de Internet.
7. integrar después dispositivos existentes Tuya/Smart Life/Sonoff, futuras Tapo y Alexa.
8. probar tablet y Zigbee.
9. validar actualizaciones, respaldos y segundo equipo.
10. piloto en otra vivienda.
11. revisar licencias, normativa, garantía y soporte..

**Entregable y aceptación:** Versión candidata replicable, con evidencia de pruebas y documentación.

## 8. Pruebas y criterios de aceptación
- Diez instalaciones consecutivas exitosas; instalación base offline; identidades independientes.
- Estabilidad con 8 GB; 30 días sin fallos críticos; recuperación tras reinicio y corte eléctrico controlado.
- Objetivos iniciales: comandos directos <1 s de procesamiento interno, primer token <3 s, generación >=8 tokens/s, precisión doméstica >=95% en pruebas controladas y cero acciones no autorizadas en el conjunto de pruebas.
- Medir picos de RAM, CPU, temperatura, latencia y presión de memoria; verificar que IA no interrumpa domótica.
- Validar pérdida de Internet, restauración completa, actualización y reversión, interfaces móviles y permisos.
- Todos los objetivos son pendientes de medición; no constituyen garantías comerciales.

## 9. Fabricación y entregables
Adquirir mini PC compatible, instalar ISO, ejecutar diagnóstico de fábrica, asignar serie e identidad, eliminar datos de prueba y habilitar asistente inicial. Entregar Hub con instrucciones y QR de vinculación; tablet opcional. Revisar licencias y marcas, seguridad eléctrica, telecomunicaciones, privacidad, garantía y soporte antes de vender en México.

Entregables: HomeAI-OS-1.0.0-amd64.iso, SHA256SUMS, firma, manifest.json, SBOM.json, código fuente, LICENSES, manuales de instalación, administración, usuario, recuperación y fabricación; catálogo de compatibilidad y reportes de rendimiento, seguridad y hardware.

## 10. Reglas para Cursor y seguimiento
Leer AGENTS.md, arquitectura y requisitos antes de modificar código. Trabajar por etapa autorizada; presentar plan para cambios importantes; no introducir secretos ni URLs de proveedores fijas; no descargar modelos durante la compilación ISO; respetar perfil de 8 GB y prioridad domótica; crear pruebas y documentar cambios; no marcar etapa terminada sin evidencia; no modificar discos físicos sin autorización. Mantener PROGRESS.md y CHANGELOG.md. Registrar por etapa responsable, estado, evidencia, incidencias y fecha de aceptación.

Cronograma objetivo: 24 semanas, sujeto a disponibilidad y resultados. Primer hito v0.1.0: entorno, Debian e infraestructura automatizada. Construir una ISO mínima de prueba temprano para reducir riesgos de instalación; la ISO de distribución se consolida en etapa 15.

## 11. Riesgos y decisiones pendientes
Rendimiento real de Yoga 370; catálogo remoto de Ollama; compatibilidad Matter/Thread; autenticación de terceros; Secure Boot; HTTPS confiable para tablets; licencias; voz local; recuperación de actualizaciones del SO; hardware comercial y normativa. No se ha construido ni validado la ISO todavía. Las etapas y criterios constituyen el plan de trabajo, no un reporte de implementación.

## 12. Guía práctica de inicio — Etapa 01

Actualización: 18 de diciembre de 2026. Estado: pendiente de ejecución y validación.

### 12.1. Entornos de trabajo

- Computadora de desarrollo: Cursor, Git y código fuente.
- Máquina virtual Debian 13: instalación, pruebas y compilación de ISO. Perfil de prueba de 8 GB de RAM, sujeto a recursos del anfitrión.
- Lenovo Yoga 370: validación física posterior; no modificar todavía su disco ni configurar dispositivos domésticos.

### 12.2. Inventario de la computadora de desarrollo (Linux)

Ejecutar primero estos comandos de diagnóstico, que no modifican el sistema:

```bash
cat /etc/os-release
lscpu
free -h
lsblk
df -h /
grep -Ec '(vmx|svm)' /proc/cpuinfo
git --version
docker --version
docker compose version
python3 --version
node --version
npm --version
cursor --version
```

Registrar los resultados. Si falta una herramienta, instalarla posteriormente según la distribución detectada. Comprobar disponibilidad de KVM y memoria suficiente antes de asignar 8 GB a una VM. Si el anfitrión no es Linux, adaptar el procedimiento.

### 12.3. Crear repositorio y estructura inicial

```bash
mkdir -p ~/Proyectos/home-ai-os
cd ~/Proyectos/home-ai-os
git init
mkdir -p documentation iso installer infrastructure core intelligence hardware integrations frontend maintenance security templates tests models LICENSES .cursor/rules
touch README.md AGENTS.md ARCHITECTURE.md REQUIREMENTS.md ROADMAP.md SECURITY.md TESTING.md PROGRESS.md CHANGELOG.md .gitignore
[ -f VERSION ] || printf '0.0.1\n' > VERSION
```

Guardar este archivo en `documentation/HomeAI-OS-Plan-Completo.md`. Completar los documentos de referencia antes de iniciar la programación. Configurar `.gitignore` para excluir secretos, archivos de entorno reales, modelos, datos de viviendas y artefactos de compilación. No subir credenciales al repositorio.

### 12.4. Lista de seguimiento inicial

- [ ] Inventariar computadora de desarrollo.
- [ ] Crear repositorio Git y estructura de directorios.
- [ ] Incorporar este plan maestro.
- [ ] Completar instrucciones permanentes para Cursor (AGENTS.md).
- [ ] Preparar QEMU/KVM y Virt-Manager, o alternativa compatible.
- [ ] Crear máquina virtual Debian 13.
- [ ] Desarrollar instalador automatizado e idempotente.
- [ ] Preparar Docker Compose con versiones fijadas.
- [ ] Instalar servicios esenciales y Ollama sin modelos.
- [ ] Validar reinicio, persistencia y consumo con 8 GB.
- [ ] Generar una ISO mínima de prueba.
- [ ] Registrar evidencia y resultados en PROGRESS.md.

### 12.5. Primer hito

Home AI OS v0.1.0: instalación reproducible de la infraestructura esencial sobre Debian limpio. La ISO mínima temprana sirve para validar el proceso de arranque e instalación; no sustituye la ISO comercial de la etapa 15. No avanzar a la configuración de dispositivos reales hasta disponer de una base estable.
