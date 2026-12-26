# Intelligence — Model Manager (`v0.4.0` — Etapa 07)

Subsistema de gestión segura de modelos LLM locales (**sin pesos en Git ni en ISO**; `models/` permanece vacío).

- [catalog.json](catalog.json): registro declarativo actualizable de modelos candidatos (licencia, idiomas, soporte de herramientas, RAM estimada y perfiles recomendados).
- [model_manager.py](model_manager.py): filtros por licencia/idioma/herramientas/RAM, validación contra presupuesto `B` (prioridad domótica en 8 GB), protección contra *path traversal* en importaciones offline y benchmark domótico simulado.
