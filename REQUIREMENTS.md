# Requisitos — Home AI OS

## Hardware objetivo
- **Arquitectura:** `amd64` (x86_64), base **Debian 13 ("Trixie")**.
- **Prototipo físico:** Lenovo Yoga 370 (validación en Etapa 16; **no modificar** su disco antes de esa etapa).
- **RAM mínima:** 8 GB · **Recomendada:** 16 GB.
- **Almacenamiento mínimo:** SSD de 128 GB.
- **Red:** Ethernet preferente; Wi-Fi como alternativa con configuración local/recuperación.
- **Modo de operación:** servidor sin pantalla o servidor con panel táctil opcional; acceso web desde Android, iPad, celulares y PC.

## Requisitos funcionales
1. **Instalación autónoma offline:** única ISO reutilizable con servicios esenciales; sin cuentas, contraseñas, tokens ni modelos LLM preinstalados.
2. **Primer arranque seguro:** identidad y secretos únicos, DHCP/mDNS con alternativa por IP, código de vinculación inicial y cierre del alta al finalizar.
3. **Asistente inicial web:** configuración de administrador, vivienda, red, hardware y alta opcional de Home Assistant e IA desde navegador sin terminal.
4. **IA adaptativa y configurable:** registro actualizable de modelos, detección de recursos, benchmark aislado con dispositivos simulados, reversión, importación offline y proveedores externos configurables desde UI (URL, endpoint, auth, clave, límites y fallback).
5. **Control seguro de domótica:** motor de intenciones primero; motor seguro de acciones con validación de permisos, confirmaciones sensibles y verificación del estado real.
6. **Operación sin IA ni Internet:** la domótica local debe mantenerse funcional sin Ollama y sin Internet cuando los dispositivos lo permitan.
7. **Integraciones y administración:** catálogo por protocolo/fabricante con activación bajo demanda, respaldo antes de cambios, reversión temporizada de red y roles `usuario`, `administrador`, `técnico`.
8. **Actualizaciones y recuperación:** manifiestos firmados, respaldo previo, healthchecks, reversión y restauración de fábrica.

## Presupuesto de memoria (IA)
Fórmula inicial:
- `B = max(0, min(0.45 * R, R - S - M))`
- `R`: RAM física total
- `S`: consumo de servicios esenciales bajo carga
- `M = max(2 GB, 0.25 * R)`: margen de seguridad

Ejemplo (perfil 8 GB con `S = 3 GB`): `M = 2 GB`, `B = max(0, min(3.6 GB, 3 GB)) = 3 GB`.
- Ajustar con mediciones reales en VM y hardware.
- **Nunca usar swap sostenida** como solución de capacidad.
- Concurrencia inicial limitada a 1 modelo conversacional en 8 GB.

## Criterios de aceptación objetivo (pendientes de medición)
- 10 instalaciones consecutivas exitosas; instalación base offline; identidades independientes.
- Estabilidad con 8 GB; 30 días sin fallos críticos; recuperación tras reinicio y corte eléctrico controlado.
- Procesamiento interno de comandos directos `< 1 s`.
- Primer token `< 3 s` y generación `>= 8 tokens/s` (en hardware apto).
- Precisión doméstica `>= 95 %` en pruebas controladas.
- **Cero acciones no autorizadas** en el conjunto de pruebas de seguridad.
