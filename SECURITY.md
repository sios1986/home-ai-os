# Seguridad — Home AI OS

Complementa [`.aidlc/Rules/extensions/security.md`](.aidlc/Rules/extensions/security.md).

## Controles fundamentales
- **Sin secretos en repositorio ni ISO:** la ISO contiene únicamente servicios esenciales, plantillas y código; nunca contraseñas, tokens, claves API ni cuentas domésticas.
- **Identidad y secretos por instalación:** generados en el primer arranque y protegidos bajo `/var/lib/homeai`.
- **Principio de mínimo privilegio:**
  - El frontend y los modelos LLM **nunca** reciben acceso a `/var/run/docker.sock`, terminal del host ni credenciales en texto plano.
  - Un agente privilegiado expone únicamente operaciones explícitas y auditadas.
- **Roles y acceso:** `usuario`, `administrador` y `técnico`; acceso técnico remoto desactivado por defecto.
- **Vinculación inicial protegida:** código temporal de vinculación en el primer arranque y cierre del alta al concluir el asistente.
- **Protección de red y APIs:** TLS (Caddy), firewall, sesiones seguras, rate limiting, validación de URLs contra SSRF y lista blanca de cabeceras para proveedores externos.
- **Privacidad:** no enviar datos domésticos a proveedores en la nube sin autorización explícita del usuario. Las claves jamás se escriben en logs ni en `aidlc-docs/`.
- **Cambios seguros:** validar, probar conexión, respaldar, aplicar, verificar y revertir si falla. Cambios de red con reversión temporizada.
- **Auditoría:** registro de cambios de configuración y acciones sobre dispositivos.
