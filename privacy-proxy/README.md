# 🛡️ Privacy Proxy

API de **tokenización reversible de PII** para LLMs: recibe texto o PDFs, detecta y
pseudonimiza datos personales sensibles (DNI/NIE, CIF, IBAN, emails, teléfonos,
tarjetas, personas, lugares) con **tokens limpios y deterministas** (`[DNI_1]`,
`[PERSON_1]`, `[IBAN_1]`…), guarda el mapa de desencriptación **cifrado con
AES-256-GCM en Redis con TTL** (Zero-Data Retention), y permite **rehidratar la
respuesta del LLM** devolviendo los datos originales.

```
Texto con PII ──► Privacy Proxy ──► "[DNI_1] firmó el contrato con IBAN [IBAN_1]" ──► LLM
                        │                                                                    │
                        ▼                                                                    ▼
              Vault Redis (AES-256-GCM, TTL 900 s) ◄──────── POST /v1/rehydrate ────────────┘
                        │
                        ▼
              "12345678Z firmó el contrato con IBAN ES47…"  (+ burn_after_reading)
```

## 1. Stack tecnológico

| Capa | Tecnología |
|---|---|
| Lenguaje / Framework | Python 3.11+ · FastAPI (asíncrono) · Pydantic v2 estricto |
| Motor PII | `presidio-analyzer` + `presidio-anonymizer` + spaCy (`es_core_news_md`, `en_core_web_md`) |
| Reconocedores custom | DNI/NIE, CIF, IBAN europeo — **con validación de dígito de control** |
| PDF | PyMuPDF (`fitz`) — extracción rápida por página |
| Vault | Redis (fallback automático a `fakeredis`/memoria) · TTL configurable (900 s) |
| Cifrado | AES-256-GCM (`cryptography`) para el mapa token→original |
| Seguridad | Auth `X-API-Key`, rate limit por key, metering con logs JSON |
| Infra | Dockerfile multi-stage + `docker-compose.yml` (API + Redis) |

> **Modos degradados:** si spaCy/los modelos no están disponibles, el servicio
> sigue funcionando con los reconocedores de patrón de Presidio (`presidio-manual`)
> o con el motor regex de contingencia (`regex`). PERSON/LOCATION requieren los
> modelos spaCy.

## 2. Estructura del proyecto

```
privacy-proxy/
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI app, middleware, /health
│   ├── api/
│   │   ├── __init__.py
│   │   ├── deps.py              # X-API-Key, rate limit, providers DI
│   │   └── v1.py                # /v1/redact/text, /v1/redact/pdf, /v1/rehydrate, /v1/usage/me
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py            # Settings (pydantic-settings, prefijo PP_)
│   │   ├── logging.py           # logs estructurados en JSON
│   │   ├── security.py          # AES-256-GCM, huella de API keys, session ids
│   │   ├── redis_client.py      # Redis → fakeredis → memoria (fallback en cascada)
│   │   └── metering.py          # UsageEvent + backend (log; listo para Stripe/DB)
│   ├── recognizers/
│   │   ├── __init__.py
│   │   ├── validators.py        # DNI/NIE, CIF, IBAN (dígitos de control, puros)
│   │   ├── es_recognizers.py    # PatternRecognizers de Presidio con validación
│   │   └── regex_engine.py      # motor de contingencia sin dependencias pesadas
│   └── services/
│       ├── __init__.py
│       ├── presidio_service.py  # detección + tokenización determinista + rehydrate
│       ├── vault_service.py     # store/load/burn del mapa cifrado con TTL
│       └── pdf_service.py       # extracción de texto por página (PyMuPDF)
├── tests/
│   ├── conftest.py
│   ├── test_validators.py       # dígitos de control (DNI, NIE, CIF, IBAN)
│   ├── test_vault.py            # AES-256-GCM + ciclo store/load/burn + TTL
│   ├── test_tokenization.py     # tokens deterministas, filtros, rehidratación
│   └── test_api_integration.py  # ciclo completo texto/PDF → LLM simulado → rehydrate
├── Dockerfile                   # multi-stage (builder venv + runtime slim, non-root)
├── docker-compose.yml           # api + redis:7-alpine con healthchecks
├── requirements.txt
├── .env.example
└── README.md
```

## 3. Arrque rápido

### Con Docker (recomendado)

```bash
cp .env.example .env
# Genera una clave real de vault:
python3 -c "import secrets; print(secrets.token_hex(32))"  # → PP_VAULT_ENCRYPTION_KEY

docker compose up --build
# API: http://localhost:8000/docs · Health: http://localhost:8000/health
```

### Local (sin Docker)

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m spacy download es_core_news_md  # (ya viene en requirements por URL)
uvicorn app.main:app --reload
```

Sin Redis levantado, el vault cae automáticamente a `fakeredis` (y en último
caso a memoria propia). `/health` informa del backend activo.

## 4. API (`/v1`)

Todas las llamadas requieren la cabecera `X-API-Key`.

### `POST /v1/redact/text`

```bash
curl -s http://localhost:8000/v1/redact/text \
  -H "X-API-Key: $PP_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Juan Pérez García, DNI 12345678Z, IBAN ES47 2100 0413 1800 0218 0002, juan@example.com",
    "language": "es",
    "entities": ["DNI", "IBAN", "EMAIL", "PERSON"]
  }'
```

```json
{
  "session_id": "sess_Xk3...",
  "redacted_text": "[PERSON_1] García, DNI [DNI_1], IBAN [IBAN_1], [EMAIL_1]",
  "entities_found": {
    "[DNI_1]":   { "entity_type": "ES_DNI",  "score": 0.99, "occurrences": 1, "length": 9 },
    "[IBAN_1]":  { "entity_type": "EU_IBAN", "score": 0.99, "occurrences": 1, "length": 24 },
    "[EMAIL_1]": { "entity_type": "EMAIL",   "score": 0.95, "occurrences": 1, "length": 16 }
  },
  "usage": { "characters_processed": 87, "entities_redacted": 4, "pages_processed": 0, "processing_time_ms": 12.4 }
}
```

`entities_found` **nunca incluye los valores originales** (solo metadatos de
auditoría). El mapa `{token: original}` vive cifrado en el vault.

### `POST /v1/redact/pdf`

```bash
curl -s http://localhost:8000/v1/redact/pdf \
  -H "X-API-Key: $PP_API_KEY" \
  -F "file=@expediente.pdf" \
  -F "language=es"
```

Extrae el texto página a página (PyMuPDF), redacta el documento completo en una
sola pasada — **los tokens son coherentes entre páginas** — y devuelve métricas
de auditoría por página junto al `session_id`.

### `POST /v1/rehydrate`

```bash
curl -s http://localhost:8000/v1/rehydrate \
  -H "X-API-Key: $PP_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "sess_Xk3...",
    "text": "El cliente [PERSON_1] con DNI [DNI_1] quedó dado de alta.",
    "burn_after_reading": true
  }'
```

`burn_after_reading` (por defecto `true`) **destruye la clave del vault
inmediatamente** tras desencriptar. Si la sesión caducó (TTL), responde `404`.

### `GET /v1/usage/me` y `GET /health`

`/v1/usage/me` devuelve las métricas acumuladas de tu API key (llamadas,
caracteres, páginas, entidades, ms de proceso) y los límites activos.
`/health` informa del estado del motor NLP (modelos cargados), la conexión a
Redis y la configuración del vault.

### Cliente Python

```python
import httpx

BASE = "http://localhost:8000"
HEADERS = {"X-API-Key": "pp-dev-key-0001"}

with httpx.Client(timeout=60) as client:
    # 1) Redactar
    r = client.post(f"{BASE}/v1/redact/text", headers=HEADERS, json={
        "text": "Juan Pérez, DNI 12345678Z, IBAN ES47 2100 0413 1800 0218 0002",
        "language": "es",
    }).json()
    session_id = r["session_id"]
    print(r["redacted_text"])  # Juan Pérez, DNI [DNI_1], IBAN [IBAN_1]...

    # 2) Enviar `r["redacted_text"]` a tu LLM de confianza...
    llm_answer = "El alta de [DNI_1] está lista. Confirmación enviada."

    # 3) Rehidratar la respuesta
    r2 = client.post(f"{BASE}/v1/rehydrate", headers=HEADERS, json={
        "session_id": session_id,
        "text": llm_answer,
        "burn_after_reading": True,
    }).json()
    print(r2["text"])  # El alta de 12345678Z está lista. ...
```

## 5. Tokenización determinista

- Marcadores cortos y semánticos: `[DNI_1]`, `[NIE_1]`, `[CIF_1]`, `[IBAN_1]`,
  `[EMAIL_1]`, `[PHONE_1]`, `[CARD_1]`, `[PERSON_1]`, `[LOC_1]` — el LLM los
  entiende y apenas gastan tokens (nada de base64).
- **La misma entidad siempre recibe el mismo token dentro de la sesión**: si un
  DNI aparece 3 veces en el PDF, las 3 apariciones son `[DNI_1]`.
- La normalización unifica variantes: `ES91 2100…` y `ES912100…` → un solo token.
- Contadores por tipo: la segunda entidad distinta del mismo tipo es `[DNI_2]`.

## 6. Reconocedores con dígito de control

| Entidad | Validación |
|---|---|
| `ES_DNI` | 8 dígitos + letra `TRWAGMYFPDXBNJZSQVHLCKE[n % 23]` |
| `ES_NIE` | X/Y/Z (=0/1/2) + 7 dígitos + letra de control |
| `ES_CIF` | letra jurídica + 7 dígitos + control (dígito `(10−Σ%10)%10` o letra `JABCDEFGHI`); reglas ABEH=numérica, NPQRSW=letra |
| `EU_IBAN` | formato + longitud por país + **mod-97** |
| Nativos Presidio | `PERSON`, `LOCATION` (spaCy es/en), `EMAIL`, `PHONE_NUMBER`, `CREDIT_CARD` (Luhn) |

Un DNI con letra de control incorrecta **no** se tokeniza (evita falsos
positivos que romperían el texto del LLM).

## 7. Seguridad y Zero-Data Retention

- El mapa `{token: original}` se cifra con **AES-256-GCM** (nonce aleatorio de
  12 bytes por operación) antes de escribirse en Redis.
- TTL por defecto **900 s** (`PP_VAULT_TTL_SECONDS`); Redis en modo
  `allkeys-lru` sin persistencia en disco.
- `burn_after_reading=true` borra la clave inmediatamente tras rehidratar.
- Las API keys se hashean (SHA-256, 12 primeros hex) para logs y metering;
  nunca se registran en claro.
- En producción, `PP_VAULT_ENCRYPTION_KEY` es obligatoria (el arranque falla
  sin ella).

## 8. Metering / Billing

Cada llamada exitosa registra un `UsageEvent` estructurado (JSON):
`api_key_id`, `endpoint`, `pages_processed`, `characters_processed`,
`entities_redacted`, `processing_time_ms`, `session_id`, `language`.

Para cobrar por uso, implementa `StripeMeteringBackend(MeteringBackend)` en
`app/core/metering.py` emitiendo eventos de meter con
`PP_STRIPE_METER_EVENT_NAME` (la interfaz y los contadores por API key ya
están cableados en Redis y expuestos en `GET /v1/usage/me`).

## 9. Tests

```bash
pip install -r requirements.txt
pytest -v
```

La suite cubre: validadores de dígito de control (DNI/NIE/CIF/IBAN), cifrado
AES-256-GCM + vault (store/load/burn/TTL), tokenización determinista y filtros
de entidades, y el **ciclo completo de integración** texto y PDF → respuesta de
LLM simulada → rehidratación exacta (incluye `404` tras burn y `415/400` en PDF).

## 10. Variables de entorno

Ver `.env.example`. Las más importantes: `PP_API_KEYS`,
`PP_VAULT_ENCRYPTION_KEY`, `PP_REDIS_URL`, `PP_VAULT_TTL_SECONDS`,
`PP_RATE_LIMIT_PER_MINUTE`, `PP_MAX_PDF_MB`, `PP_MAX_TEXT_CHARS`.