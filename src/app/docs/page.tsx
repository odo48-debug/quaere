"use client";

import { useLocale } from "@/lib/i18n";

const PYTHON_MAIN_ES = `import httpx, json, psycopg
from openai import OpenAI

QUAERE_URL = "https://quaere-production.up.railway.app"
HEADERS = {"X-API-Key": "tu-clave-quaere"}

# 1) Extrae texto ordenado y oculta PII antes de llamar al LLM
with open("factura.pdf", "rb") as f:
    r = httpx.post(
        f"{QUAERE_URL}/v1/redact",
        headers=HEADERS,
        files={"file": ("factura.pdf", f, "application/pdf")},
        data={"language": "es"},
        timeout=60,
    )
r.raise_for_status()
redacted = r.json()

# 2) Tu LLM estructura el documento en JSON usando los marcadores ([PERSON_1], [IBAN_1]...)
llm = OpenAI()
resp = llm.chat.completions.create(
    model="gpt-4o-mini",
    response_format={"type": "json_object"},
    messages=[
        {"role": "system", "content": "Devuelve JSON con: invoice_number, holder, tax_id, iban, total (number). Conserva las etiquetas [TIPO_n]."},
        {"role": "user", "content": redacted["redacted_text"]},
    ],
)
llm_json = json.loads(resp.choices[0].message.content)

# 3) Rehidratación recursiva segura (no rompe comillas ni tipos numéricos)
row = httpx.post(
    f"{QUAERE_URL}/v1/rehydrate/json",
    headers=HEADERS,
    json={"data": llm_json, "mapping": redacted["mapping"]},
).json()["data"]

# 4) INSERT directo en PostgreSQL / ERP
with psycopg.connect("postgresql://...") as conn:
    conn.execute(
        "INSERT INTO invoices (invoice_number, holder, tax_id, iban, total) VALUES (%(invoice_number)s, %(holder)s, %(tax_id)s, %(iban)s, %(total)s)",
        row,
    )`;

const PYTHON_MAIN_EN = `import httpx, json, psycopg
from openai import OpenAI

QUAERE_URL = "https://quaere-production.up.railway.app"
HEADERS = {"X-API-Key": "your-quaere-key"}

# 1) Extract reading-order text and mask PII before calling your LLM
with open("w9_form.pdf", "rb") as f:
    r = httpx.post(
        f"{QUAERE_URL}/v1/redact",
        headers=HEADERS,
        files={"file": ("w9_form.pdf", f, "application/pdf")},
        data={"language": "en"},
        timeout=60,
    )
r.raise_for_status()
redacted = r.json()

# 2) Your LLM structures the document into JSON using placeholders ([PERSON_1], [SSN_1]...)
llm = OpenAI()
resp = llm.chat.completions.create(
    model="gpt-4o-mini",
    response_format={"type": "json_object"},
    messages=[
        {"role": "system", "content": "Return JSON with: taxpayer_name, business_name, ssn, ein, address. Preserve [TYPE_n] tags verbatim."},
        {"role": "user", "content": redacted["redacted_text"]},
    ],
)
llm_json = json.loads(resp.choices[0].message.content)

# 3) Quote-safe recursive JSON rehydration (keeps numbers/booleans intact)
row = httpx.post(
    f"{QUAERE_URL}/v1/rehydrate/json",
    headers=HEADERS,
    json={"data": llm_json, "mapping": redacted["mapping"]},
).json()["data"]

# 4) Direct INSERT into PostgreSQL / Snowflake / ERP
with psycopg.connect("postgresql://...") as conn:
    conn.execute(
        "INSERT INTO vendors (taxpayer_name, business_name, ssn, ein, address) VALUES (%(taxpayer_name)s, %(business_name)s, %(ssn)s, %(ein)s, %(address)s)",
        row,
    )`;

const CURL_REHYDRATE_JSON_ES = `curl -s https://quaere-production.up.railway.app/v1/rehydrate/json \\
  -H "X-API-Key: $PP_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "data": {
      "numero_factura": "Fra 06/26",
      "titular": "[PERSON_1]",
      "nif": "[DNI_1]",
      "iban": "[IBAN_1]",
      "total": 1260.08
    },
    "mapping": {
      "[PERSON_1]": "Ana Ejemplo Ruiz",
      "[DNI_1]": "12345678Z",
      "[IBAN_1]": "ES47 2100-0413-1800-0218-0002"
    }
  }'`;

const CURL_REHYDRATE_JSON_EN = `curl -s https://quaere-production.up.railway.app/v1/rehydrate/json \\
  -H "X-API-Key: $PP_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "data": {
      "invoice_number": "INV-2026-0842",
      "vendor_contact": "[PERSON_1]",
      "ein": "[EIN_1]",
      "aba_routing": "[ROUTING_1]",
      "total_usd": 9093.00
    },
    "mapping": {
      "[PERSON_1]": "Sarah J. Jenkins",
      "[EIN_1]": "12-3456789",
      "[ROUTING_1]": "021000021"
    }
  }'`;

const CURL_EXTRACT_SCHEMA_ES = `curl -s https://quaere-production.up.railway.app/v1/extract \\
  -H "X-API-Key: $PP_API_KEY" \\
  -H "X-LLM-Provider: anthropic" \\
  -H "X-LLM-Model: claude-haiku-5-5" \\
  -H "X-LLM-API-Key: $ANTHROPIC_API_KEY" \\
  -F "file=@factura.pdf" \\
  -F "language=es" \\
  -F 'json_schema={"type":"object","properties":{"invoice_number":{"type":"string"},"holder":{"type":"string"},"tax_id":{"type":"string"},"iban":{"type":"string"},"total":{"type":"number"}},"required":["invoice_number","holder","total"]}'`;

const CURL_EXTRACT_SCHEMA_EN = `curl -s https://quaere-production.up.railway.app/v1/extract \\
  -H "X-API-Key: $PP_API_KEY" \\
  -H "X-LLM-Provider: openai" \\
  -H "X-LLM-Model: gpt-4o-mini" \\
  -H "X-LLM-API-Key: $OPENAI_API_KEY" \\
  -F "file=@w9_form.pdf" \\
  -F "language=en" \\
  -F 'json_schema={"type":"object","properties":{"taxpayer_name":{"type":"string"},"ssn":{"type":"string"},"ein":{"type":"string"},"address":{"type":"string"}},"required":["taxpayer_name","ssn"]}'`;

const CURL_REDACT_ES = `curl -s http://localhost:8000/v1/redact \\
  -H "X-API-Key: $PP_API_KEY" \\
  -F "file=@nota_simple.pdf" \\
  -F "language=es"`;

const CURL_REDACT_EN = `curl -s http://localhost:8000/v1/redact \\
  -H "X-API-Key: $PP_API_KEY" \\
  -F "file=@w9_form.pdf" \\
  -F "language=en"`;

const RESP_REDACT_ES = `{
  "redacted_text": "Titular: [PERSON_1], DNI [DNI_1], IBAN [IBAN_1]...",
  "mapping": {
    "[PERSON_1]": "Ana Ejemplo Ruiz",
    "[DNI_1]": "12345678Z",
    "[IBAN_1]": "ES47 2100 0413 1800 0218 0002"
  },
  "source_type": "pdf",
  "ocr_engine": "pymupdf",
  "ocr_pages": 0,
  "audit_id": "aud_9fK3mP8xQ2vL",
  "document_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "usage": {
    "characters_processed": 1840,
    "entities_redacted": 3,
    "pages_processed": 2,
    "processing_time_ms": 18.4
  }
}`;

const RESP_REDACT_EN = `{
  "redacted_text": "Taxpayer: [PERSON_1], SSN [SSN_1], Employer EIN [EIN_1], Routing [ROUTING_1]...",
  "mapping": {
    "[PERSON_1]": "Michael R. Carter",
    "[SSN_1]": "123-45-6789",
    "[EIN_1]": "94-1687665",
    "[ROUTING_1]": "021000021"
  },
  "source_type": "pdf",
  "ocr_engine": "pymupdf",
  "ocr_pages": 0,
  "audit_id": "aud_9fK3mP8xQ2vL",
  "document_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "usage": {
    "characters_processed": 1920,
    "entities_redacted": 4,
    "pages_processed": 1,
    "processing_time_ms": 16.2
  }
}`;

const CURL_AUDIT = `curl -s http://localhost:8000/v1/audit?limit=20 \\
  -H "X-API-Key: $PP_API_KEY"`;

const MCP_CONFIG_ES = `{
  "mcpServers": {
    "quaere": {
      "command": "npx",
      "args": ["-y", "quaere-mcp"],
      "env": {
        "QUAERE_API_KEY": "pp_live_tu_clave",
        "QUAERE_API_URL": "https://quaere-production.up.railway.app",
        "QUAERE_DEFAULT_LANGUAGE": "es"
      }
    }
  }
}`;

const MCP_CONFIG_EN = `{
  "mcpServers": {
    "quaere": {
      "command": "npx",
      "args": ["-y", "quaere-mcp"],
      "env": {
        "QUAERE_API_KEY": "pp_live_your_key",
        "QUAERE_API_URL": "https://quaere-production.up.railway.app",
        "QUAERE_DEFAULT_LANGUAGE": "en"
      }
    }
  }
}`;

const ENTITIES_ES: Array<[string, string, string]> = [
  ["US_SSN", "Social Security Number (EE. UU.)", "9 dígitos verificados según reglas SSA (sin 000/666/900+)"],
  ["US_EIN", "Employer Identification Number (IRS)", "Formato XX-XXXXXXX con prefijos oficiales de campus IRS"],
  ["US_ITIN", "Individual Taxpayer ID Number (IRS)", "9XX-XX-XXXX con rangos de grupo oficiales del IRS"],
  ["US_ABA_ROUTING", "ABA Routing Transit Number (ACH/Wire)", "Prefijo Federal Reserve + checksum mod-10 (3, 7, 1)"],
  ["US_PHONE", "Teléfono estadounidense (NANP)", "10 dígitos (+1 opcional) excluyendo códigos N11"],
  ["ES_DNI", "DNI español (con o sin puntos/guion)", "8 dígitos + letra TRWAGMYFPDXBNJZSQVHLCKE[n % 23]"],
  ["ES_NIE", "NIE español", "X/Y/Z (=0/1/2) + 7 dígitos + letra de control"],
  ["ES_CIF", "CIF / NIF persona jurídica", "Suma posicional + control numérico o letra JABCDEFGHI"],
  ["EU_IBAN", "IBAN europeo", "Formato + longitud por país + verificación mod-97"],
  ["ES_CCC", "Cuenta bancaria española (CCC)", "20 dígitos con doble control mod-11"],
  ["ES_PHONE", "Teléfono español", "Móvil/fijo nacional con o sin prefijo +34"],
  ["PERSON", "Nombres, titulares, contribuyentes y firmantes", "spaCy NER (es/en) + heurística fiscal/legal bilingüe"],
  ["LOCATION", "Direcciones postales US (State + ZIP) y ES", "spaCy NER + patrones viales y códigos postales US/ES"],
  ["EMAIL", "Correos electrónicos", "Reconocedor de patrón RFC"],
  ["CREDIT_CARD", "Tarjetas bancarias", "Patrón + verificación Luhn"],
];

const ENTITIES_EN: Array<[string, string, string]> = [
  ["US_SSN", "US Social Security Number (`[SSN_n]`)", "9 digits validated against SSA area/group/serial rules"],
  ["US_EIN", "US Employer Identification Number (`[EIN_n]`)", "XX-XXXXXXX validated against official IRS campus prefixes"],
  ["US_ITIN", "US Individual Taxpayer ID (`[ITIN_n]`)", "9XX-XX-XXXX validated against official IRS group ranges"],
  ["US_ABA_ROUTING", "US ABA Routing Transit Number (`[ROUTING_n]`)", "Federal Reserve prefix + official 3-7-1 mod-10 checksum"],
  ["US_PHONE", "US NANP Phone Number (`[PHONE_n]`)", "10-digit NANP (+1 optional), excluding N11 service codes"],
  ["CREDIT_CARD", "Payment / Credit Cards (`[CARD_n]`)", "13–19 digits + Luhn check digit verification"],
  ["PERSON", "Taxpayers, employees, patients & signatories (`[PERSON_n]`)", "spaCy NER (en/es) + tax/legal form heuristics"],
  ["LOCATION", "US street addresses, City/State/ZIP & EU addresses (`[LOC_n]`)", "spaCy NER + US State/ZIP+4 & EU postal patterns"],
  ["EMAIL", "Email addresses (`[EMAIL_n]`)", "Deterministic pattern recognizer"],
  ["EU_IBAN", "International Bank Account Number (`[IBAN_n]`)", "Country length + ISO 13616 mod-97 verification"],
  ["ES_DNI / NIE / CIF", "Spanish National & Corporate Tax IDs", "Modulo-23 & positional check-digit verification"],
];

function Block({ title, code }: { title: string; code: string }) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="border-b border-slate-800 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
        {title}
      </div>
      <pre className="overflow-x-auto p-4 text-[12.5px] leading-relaxed text-slate-300">
        <code>{code}</code>
      </pre>
    </div>
  );
}

export default function DocsPage() {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const entities = isEn ? ENTITIES_EN : ENTITIES_ES;

  return (
    <div className="mx-auto max-w-4xl px-4 py-16 sm:px-6">
      <p className="text-sm font-semibold uppercase tracking-wide text-emerald-400">
        {isEn ? "Simple API · Zero LLM key custody" : "API simple · Sin custodiar claves de IA"}
      </p>
      <h1 className="mt-2 text-4xl font-bold tracking-tight text-white">
        {isEn ? "API Documentation" : "Documentación de la API"}
      </h1>
      <p className="mt-4 max-w-2xl text-slate-400">
        {isEn ? (
          <>
            Extract text from digital or scanned PDFs and images, mask sensitive PII, and receive{" "}
            <code className="rounded bg-slate-800 px-1.5 py-0.5 text-emerald-300">
              redacted_text
            </code>{" "}
            plus{" "}
            <code className="rounded bg-slate-800 px-1.5 py-0.5 text-emerald-300">mapping</code>.
            Call any LLM with your own credentials and restore real values locally.
          </>
        ) : (
          <>
            Extrae texto de PDFs (digitales o escaneados) e imágenes, oculta los datos sensibles y
            devuelve{" "}
            <code className="rounded bg-slate-800 px-1.5 py-0.5 text-emerald-300">
              redacted_text
            </code>{" "}
            junto con{" "}
            <code className="rounded bg-slate-800 px-1.5 py-0.5 text-emerald-300">mapping</code>.
            Tú llamas a tu LLM con tu propia cuenta y restauras los datos en tu lado.
          </>
        )}
      </p>

      <div className="mt-6 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4 text-sm text-slate-300">
        {isEn ? (
          <>
            <strong className="text-emerald-300">Self-hosted VPC deployment:</strong> for strict
            HIPAA, SOC 2, or GLBA environments where documents must never leave your network, deploy
            Quaere (<code className="text-slate-200">privacy-proxy/</code>) inside your own
            AWS/GCP/Azure VPC or on-prem Docker.
          </>
        ) : (
          <>
            <strong className="text-emerald-300">Despliegue en tu infraestructura:</strong> si no
            quieres que ningún documento salga de tu red ni pase por un servidor externo, despliega
            Quaere (<code className="text-slate-200">privacy-proxy/</code>) en tu propia VPC o
            Docker on-premise.
          </>
        )}
      </div>

      <div className="mt-12 space-y-14">
        <section>
          <h2 className="flex items-center gap-3 text-2xl font-bold text-white">
            <span className="rounded-lg bg-emerald-500/15 px-2.5 py-1 font-mono text-sm text-emerald-400">
              POST
            </span>
            /v1/redact
          </h2>
          <p className="mt-3 text-slate-400">
            {isEn ? (
              <>
                Accepts a PDF or image (<code className="text-slate-300">PNG</code>,{" "}
                <code className="text-slate-300">JPEG</code>,{" "}
                <code className="text-slate-300">WEBP</code>,{" "}
                <code className="text-slate-300">TIFF</code>,{" "}
                <code className="text-slate-300">BMP</code>) and{" "}
                <code className="text-slate-300">language=en|es</code>. Runs PyMuPDF + local ONNX
                OCR, replaces PII with deterministic placeholders, and returns{" "}
                <code className="text-slate-300">redacted_text</code> +{" "}
                <code className="text-slate-300">mapping</code> without storing anything.
              </>
            ) : (
              <>
                Acepta un PDF o imagen (<code className="text-slate-300">PNG</code>,{" "}
                <code className="text-slate-300">JPEG</code>,{" "}
                <code className="text-slate-300">WEBP</code>,{" "}
                <code className="text-slate-300">TIFF</code>,{" "}
                <code className="text-slate-300">BMP</code>) y{" "}
                <code className="text-slate-300">language=es|en</code>. Ejecuta PyMuPDF + OCR local,
                sustituye la PII por etiquetas deterministas y devuelve el texto anonimizado + la
                tabla <code className="text-slate-300">mapping</code>.
              </>
            )}
          </p>
          <div className="mt-5 space-y-4">
            <Block
              title={
                isEn
                  ? "End-to-end Python: PDF → Quaere → OpenAI JSON → PostgreSQL"
                  : "Flujo completo Python: PDF → Quaere → OpenAI JSON → PostgreSQL"
              }
              code={isEn ? PYTHON_MAIN_EN : PYTHON_MAIN_ES}
            />
            <Block title="cURL" code={isEn ? CURL_REDACT_EN : CURL_REDACT_ES} />
            <Block title="Response 200" code={isEn ? RESP_REDACT_EN : RESP_REDACT_ES} />
          </div>
        </section>

        <section>
          <h2 className="flex items-center gap-3 text-2xl font-bold text-white">
            <span className="rounded-lg bg-emerald-500/15 px-2.5 py-1 font-mono text-sm text-emerald-400">
              POST
            </span>
            /v1/rehydrate/json
          </h2>
          <p className="mt-3 text-slate-400">
            {isEn ? (
              <>
                Recursively restores placeholders inside any JSON object or array returned by your
                LLM without breaking quotes, newlines, or numeric/boolean SQL column types. Ideal
                for <strong className="text-slate-200">n8n, Make, Zapier, and ETL pipelines</strong>.
              </>
            ) : (
              <>
                Restaura recursivamente los marcadores dentro de cualquier objeto o array JSON
                devuelto por tu LLM sin romper comillas, saltos de línea ni tipos numéricos o
                booleanos de tu base de datos. Ideal para{" "}
                <strong className="text-slate-200">n8n, Make, Zapier y pipelines ETL</strong>.
              </>
            )}
          </p>
          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-300">
            <p className="font-semibold text-emerald-300">
              {isEn ? "n8n / Make 4-node automation recipe:" : "Receta en 4 nodos para n8n / Make:"}
            </p>
            <ol className="mt-2 list-decimal space-y-1 pl-4 text-slate-400">
              <li>
                {isEn
                  ? "Trigger (Gmail / Drive / S3 / Webhook) receives the PDF or scanned image."
                  : "Trigger (Gmail / Drive / S3 / Webhook) recibe el PDF o imagen escaneada."}
              </li>
              <li>
                {isEn
                  ? "HTTP Request → POST /v1/redact returns redacted_text + mapping."
                  : "HTTP Request → POST /v1/redact devuelve redacted_text + mapping."}
              </li>
              <li>
                {isEn
                  ? "OpenAI / Claude node extracts structured JSON from redacted_text (0 PII sent)."
                  : "Nodo OpenAI / Claude extrae el JSON estructurado desde redacted_text (0 PII enviada)."}
              </li>
              <li>
                {isEn
                  ? "HTTP Request → POST /v1/rehydrate/json restores real values → Postgres / Supabase / ERP Insert."
                  : "HTTP Request → POST /v1/rehydrate/json restaura los datos reales → Insert en PostgreSQL / Supabase / ERP."}
              </li>
            </ol>
          </div>
          <div className="mt-5">
            <Block
              title="cURL · POST /v1/rehydrate/json"
              code={isEn ? CURL_REHYDRATE_JSON_EN : CURL_REHYDRATE_JSON_ES}
            />
          </div>
        </section>

        <section>
          <h2 className="flex items-center gap-3 text-2xl font-bold text-white">
            <span className="rounded-lg bg-emerald-500/15 px-2.5 py-1 font-mono text-sm text-emerald-400">
              POST
            </span>
            /v1/extract (JSON Schema)
          </h2>
          <p className="mt-3 text-slate-400">
            {isEn ? (
              <>
                Optional single-call BYOK gateway: pass your exact{" "}
                <code className="text-slate-300">json_schema</code> (matching your SQL columns) and
                your LLM headers; Quaere masks the document, extracts strict JSON, rehydrates
                recursively, and burns the ephemeral vault key immediately.
              </>
            ) : (
              <>
                Pasarela BYOK opcional en una sola llamada: pasa tu{" "}
                <code className="text-slate-300">json_schema</code> exacto (con los nombres y tipos
                de tus columnas SQL) y tus cabeceras de LLM; Quaere oculta la PII, extrae el JSON,
                lo rehidrata de forma segura y quema la clave al instante.
              </>
            )}
          </p>
          <div className="mt-5">
            <Block
              title="cURL · POST /v1/extract + json_schema"
              code={isEn ? CURL_EXTRACT_SCHEMA_EN : CURL_EXTRACT_SCHEMA_ES}
            />
          </div>
        </section>

        <section>
          <h2 className="flex items-center gap-3 text-2xl font-bold text-white">
            <span className="rounded-lg bg-emerald-500/15 px-2.5 py-1 font-mono text-sm text-emerald-400">
              GET
            </span>
            /v1/audit
          </h2>
          <p className="mt-3 text-slate-400">
            {isEn ? (
              <>
                Returns Zero-PII cryptographic audit receipts (
                <code className="text-slate-300">audit_id</code>,{" "}
                <code className="text-slate-300">document_sha256</code>, masked entity counts by
                type, and processing latencies).
              </>
            ) : (
              <>
                Devuelve el historial de recibos de auditoría sin PII (
                <code className="text-slate-300">audit_id</code>,{" "}
                <code className="text-slate-300">document_sha256</code>, entidades ocultadas por
                tipo y tiempos de proceso).
              </>
            )}
          </p>
          <div className="mt-5">
            <Block title="Request" code={CURL_AUDIT} />
          </div>
        </section>

        <section>
          <h2 className="flex items-center gap-3 text-2xl font-bold text-white">
            <span className="rounded-lg bg-sky-500/15 px-2.5 py-1 font-mono text-sm text-sky-300">
              MCP
            </span>
            {isEn
              ? "Claude Desktop · Cursor · Antigravity (quaere-mcp)"
              : "Servidor MCP para Claude Desktop, Cursor y Antigravity"}
          </h2>
          <p className="mt-3 text-slate-400">
            {isEn ? (
              <>
                Let AI agents analyze local PDFs, scans, and text files with{" "}
                <strong className="text-slate-200">Zero PII entering the LLM context</strong>.{" "}
                <code className="text-emerald-300">quaere_read_document</code> keeps the decryption{" "}
                <code className="text-slate-300">mapping</code> strictly inside local MCP memory,
                and <code className="text-emerald-300">quaere_save_result</code> restores real
                values directly onto disk without showing them to the model.
              </>
            ) : (
              <>
                Permite que Claude Desktop, Cursor o Antigravity lean PDFs e imágenes locales con{" "}
                <strong className="text-slate-200">cero datos reales en el contexto del LLM</strong>.{" "}
                <code className="text-emerald-300">quaere_read_document</code> guarda el{" "}
                <code className="text-slate-300">mapping</code> en tu ordenador y{" "}
                <code className="text-emerald-300">quaere_save_result</code> restaura los datos
                directamente en tu disco sin que la IA llegue a verlos.
              </>
            )}
          </p>
          <div className="mt-5">
            <Block
              title="claude_desktop_config.json / .cursor/mcp.json"
              code={isEn ? MCP_CONFIG_EN : MCP_CONFIG_ES}
            />
          </div>
        </section>

        <section>
          <h2 className="text-2xl font-bold text-white">
            {isEn
              ? "Supported US & European PII entities"
              : "Entidades de EE. UU., España y Europa cubiertas"}
          </h2>
          <div className="mt-5 overflow-x-auto rounded-xl border border-slate-800">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-900/80 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-4 py-3">{isEn ? "Type" : "Tipo"}</th>
                  <th className="px-4 py-3">{isEn ? "Coverage" : "Cobertura"}</th>
                  <th className="px-4 py-3">{isEn ? "Validation" : "Validación"}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 text-slate-300">
                {entities.map(([type, desc, validation]) => (
                  <tr key={type} className="bg-slate-900/30">
                    <td className="px-4 py-3 font-mono text-emerald-300">{type}</td>
                    <td className="px-4 py-3">{desc}</td>
                    <td className="px-4 py-3 text-slate-400">{validation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
