# Quaere — Guía de Despliegue en Producción (Beta)

**Quaere** soporta dos estrategias listas para producción (Europa / EE. UU.):

- **Opción A (Recomendada para VPC propia / RGPD / HIPAA / SOC 2):** VPS o VPC privada (Hetzner, OVH, AWS, GCP) con Docker Compose + Caddy HTTPS automático.
- **Opción B (PaaS gestionado):** Frontend en **Vercel** + Backend de Quaere (`privacy-proxy/`) y Redis en **Railway / Render**.

---

## 1. Generar secretos reales

Antes de desplegar en cualquiera de las dos opciones, genera claves criptográficas reales:

```bash
python scripts/generate-secrets.py
```

En `PP_ENVIRONMENT=prod`, el backend **abortará el arranque** si falta `PP_VAULT_ENCRYPTION_KEY`, si se mantienen claves de desarrollo (`pp-dev-key-*`) o si Redis real no está conectado.

---

## Opción A: VPS Europeo con Docker Compose + Caddy (HTTPS automático)

1. Apunta dos registros DNS `A` hacia la IP de tu servidor:
   - `app.tudominio.es` → IP del VPS
   - `api.tudominio.es` → IP del VPS
2. Crea `.env.prod` a partir de `.env.prod.example` y pega los secretos generados:
   ```bash
   cp .env.prod.example .env.prod
   nano .env.prod
   ```
3. Levanta todo el stack (Caddy + Next.js + FastAPI + Redis RAM-only):
   ```bash
   docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
   ```
4. Revisa el estado de los contenedores:
   ```bash
   docker compose --env-file .env.prod -f docker-compose.prod.yml ps
   ```

> Caddy emitirá los certificados TLS de Let's Encrypt automáticamente para ambos dominios. Redis corre únicamente en la red interna `internal` sin persistencia en disco (`--save "" --appendonly no`).

---

## Opción B: Vercel (Frontend) + Railway / Render (Backend + Redis)

### 1. Despliega `privacy-proxy/` + Redis en Railway o Render
- Crea un servicio **Redis** (configurado sin persistencia en disco si el proveedor lo permite).
- Crea un servicio Docker apuntando al directorio `privacy-proxy/` (usa `privacy-proxy/Dockerfile`, que respeta automáticamente `${PORT}`).
- Configura sus variables de entorno:
  - `PP_ENVIRONMENT=prod`
  - `PP_VAULT_ENCRYPTION_KEY=<64 hex chars>`
  - `PP_API_KEYS=<tu clave pp_live_...>`
  - `PP_REDIS_URL=<URL interna del servicio Redis>`
  - `PP_CORS_ORIGINS=https://tu-app.vercel.app` (opcional)

### 2. Despliega la raíz en Vercel
- Importa el repositorio raíz en Vercel (Next.js se detecta automáticamente).
- Configura las variables de entorno en Vercel:
  - `PRIVACY_PROXY_URL=https://tu-backend.up.railway.app`
  - `PRIVACY_PROXY_API_KEY=<misma clave pp_live_... que en PP_API_KEYS>`

---

## 2. Verificación post-despliegue

1. **Estado del backend:**
   ```bash
   curl -i https://api.tudominio.es/health
   ```
   Debe devolver HTTP `200`, `"redis": {"connected": true, "backend": "redis"}` y `"nlp"` / `"ocr"` cargados.

2. **Estado del frontend + conexión interna:**
   ```bash
   curl -i https://app.tudominio.es/api/health
   ```
   Debe devolver `{"ok": true, "proxy": "ok", ...}`.

3. **Prueba real de `POST /v1/redact` y cabeceras de no-caché:**
   ```bash
   curl -i -X POST https://api.tudominio.es/v1/redact \
     -H "X-API-Key: TU_CLAVE_PP_LIVE" \
     -F "file=@nota_simple.pdf"
   ```
   Verifica que la respuesta incluye `Cache-Control: no-store, no-cache, must-revalidate` y `X-Content-Type-Options: nosniff`.

