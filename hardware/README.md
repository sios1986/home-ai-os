# Hardware y recursos (`v0.2.1` — Etapa 05)

Módulo de solo lectura (solo biblioteca estándar de Python) para:
- Detectar CPU, arquitectura, RAM/swap/PSI, GPU, disco, red, USB y temperaturas (`hardware/detector.py`).
- Asignar perfiles `8gb`, `16gb`, `32gb`, `64gb` y calcular el presupuesto de IA (`hardware/profiles.py`):
  `M = max(2 GiB, 0.25 * R)` · `B = max(0, min(0.45 * R, R - S - M))`.
- Supervisar presión de memoria con prioridad domótica (`normal`, `warning`, `critical` → `unload_ai_protect_domotics`).

## Uso por CLI

```bash
python3 -m hardware.cli
python3 -m hardware.cli --json
```
