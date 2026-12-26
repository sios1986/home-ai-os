# Frontend — Asistente inicial (`v0.3.0` — Etapa 06)

Interfaz **mobile-first** construida con **React 18 + TypeScript + Tailwind CSS + Vite**, servida como archivos estáticos desde `homeai-caddy` bajo **`/setup/`** (sin contenedor extra para proteger el perfil de 8 GB RAM).

- **Seguridad:** sin acceso a `/var/run/docker.sock`, sin credenciales ni URLs de proveedores externos fijas; los tokens de Home Assistant e IA solo se envían al Core para cifrado Fernet.
- **Desarrollo local:**
  ```bash
  cd frontend
  npm install
  npm run dev
  ```
- **Build de producción (`frontend/dist/`, ignorado en Git):**
  ```bash
  cd frontend
  npm run build
  ```
