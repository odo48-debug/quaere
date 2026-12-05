# 🛡️ Quaere

**Secure document data through LLMs — Reversible PII anonymization for US & European documents.**  
*Extrae y analiza documentos con cualquier LLM sin exponer datos personales sensibles.*

---

## English Overview

**Quaere** extracts text from digital/scanned PDFs and images (PyMuPDF + local ONNX OCR), masks sensitive PII with deterministic placeholders (`[PERSON_1]`, `[SSN_1]`, `[EIN_1]`, `[ROUTING_1]`, `[IBAN_1]`, `[DNI_1]`), and returns `redacted_text` + `mapping` so your backend can call **any LLM** (Claude, GPT, Gemini, Bedrock, local models) using your own credentials—with **Zero-Data Retention**.

- **US Identifiers (checksum/rule verified):** `US_SSN`, `US_EIN`, `US_ITIN`, `US_ABA_ROUTING` (3-7-1 mod-10), `US_PHONE` (NANP), US street & `City, ST ZIP+4` addresses.
- **EU / Spanish Identifiers (check-digit verified):** `ES_DNI`, `ES_NIE`, `ES_CIF`, `EU_IBAN` (mod-97), `ES_CCC` (double mod-11), `ES_PHONE`.
- **Universal PII:** `PERSON`, `LOCATION`, `EMAIL`, `CREDIT_CARD` (Luhn).
- **Bilingual UI (`ES | EN`):** Built-in language switch with US (*W-9, ACH Invoice, W-2*) and Spanish (*Nota Simple, Factura, Nómina*) interactive demos.

### 10-Line Python Quickstart

```python
import httpx

with open("w9_form.pdf", "rb") as f:
    r = httpx.post(
        "http://localhost:8000/v1/redact",
        headers={"X-API-Key": "your-api-key"},
        files={"file": ("w9_form.pdf", f, "application/pdf")},
        data={"language": "en"},
        timeout=60,
    )
data = r.json()

clean_text = data["redacted_text"]  # "Taxpayer: [PERSON_1], SSN [SSN_1]..."
mapping = data["mapping"]           # stays on your side, never sent to the LLM

reply = call_my_llm(clean_text)     # your LLM, your own API key
for token, real_value in mapping.items():
    reply = reply.replace(token, real_value)
```

---

## Resumen en Español

**Quaere** extrae el texto de tus PDFs (digitales o escaneados) e imágenes mediante PyMuPDF + OCR local, oculta los datos identificativos con etiquetas deterministas reversibles y te devuelve `redacted_text` + `mapping` para que llames a tu propio LLM sin compartir tus claves de IA ni exponer PII real (arquitectura **Zero-Data Retention** lista para RGPD, HIPAA y SOC 2).

---

## Local Development / Desarrollo local

### 1. Backend API (`privacy-proxy/`)

```bash
python -m uvicorn app.main:app --reload --port 8000 --app-dir privacy-proxy
```

### 2. Web Console (`Next.js 16`)

```bash
npm install
npm run dev
```

Open `http://localhost:3000` (API docs at `http://localhost:8000/docs`).

## MCP Server (`quaere-mcp`)

Use Quaere directly inside **Claude Desktop, Cursor, Windsurf, or Antigravity** with Zero-PII exposed to the LLM context (`quaere_read_document` masks files and keeps `mapping` locally; `quaere_save_result` writes rehydrated files directly to disk):

```json
{
  "mcpServers": {
    "quaere": {
      "command": "npx",
      "args": ["-y", "quaere-mcp"],
      "env": {
        "QUAERE_API_KEY": "pp_live_your_api_key",
        "QUAERE_API_URL": "https://quaere-production.up.railway.app",
        "QUAERE_DEFAULT_LANGUAGE": "en"
      }
    }
  }
}
```

See [quaere-mcp/README.md](./quaere-mcp/README.md) for local development config.

## Production Deployment / Despliegue

See [DEPLOY.md](./DEPLOY.md) for self-hosted Docker Compose + Caddy HTTPS (`docker-compose.prod.yml`) or Vercel + Railway/Render setup.

