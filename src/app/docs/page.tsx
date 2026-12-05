import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "API Docs — POST /v1/redact",
  description:
    "Extrae texto de PDFs e imágenes, oculta la PII con etiquetas reversibles y devuelve redacted_text + mapping para usar con cualquier LLM.",
};

const PYTHON_MAIN = `import httpx

with open("nota_simple.pdf", "rb") as f:
    r = httpx.post(
        "http://localhost:8000/v1/redact",
        headers={"X-API-Key": "tu-clave"},
        files={"file": ("nota_simple.pdf", f, "application/pdf")},
        timeout=60,
    )
r.raise_for_status()
data = r.json()

texto = data["redacted_text"]   # "Titular: [PERSON_1], DNI [DNI_1]..."
tabla = data["mapping"]         # {"[PERSON_1]": "Ana Ejemplo", ...} nunca va al LLM

respuesta = mi_llm(texto)       # función del cliente, con su proveedor y su clave

for etiqueta, valor in tabla.items():
    respuesta = respuesta.replace(etiqueta, valor)`;

const CURL_REDACT = `curl -s http://localhost:8000/v1/redact \\
  -H "X-API-Key: $PP_API_KEY" \\
  -F "file=@nota_simple.pdf" \\
  -F "language=es"`;

const RESP_REDACT = `{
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

const CURL_AUDIT = `curl -s http://localhost:8000/v1/audit?limit=20 \\
  -H "X-API-Key: $PP_API_KEY"`;

const ENTITIES: Array<[string, string, string]> = [
  ["ES_DNI", "DNI español (con o sin puntos/guion)", "8 dígitos + letra TRWAGMYFPDXBNJZSQVHLCKE[n % 23]"],
  ["ES_NIE", "NIE español", "X/Y/Z (=0/1/2) + 7 dígitos + letra de control"],
  ["ES_CIF", "CIF / NIF persona jurídica", "Suma posicional + control numérico o letra JABCDEFGHI"],
  ["EU_IBAN", "IBAN europeo", "Formato + longitud por país + verificación mod-97"],
  ["ES_CCC", "Cuenta bancaria española (CCC)", "20 dígitos con doble control mod-11"],
  ["ES_PHONE", "Teléfono español", "Móvil/fijo nacional con o sin prefijo +34"],
  ["PERSON", "Nombres y titulares registrales/legales", "spaCy NER + heurística registral/notarial española"],
  ["LOCATION", "Direcciones, códigos postales y municipios", "spaCy NER + patrones postales y viales españoles"],
  ["EMAIL", "Correos electrónicos", "Reconocedor de patrón"],
  ["CREDIT_CARD", "Tarjetas bancarias", "Patrón + verificación Luhn"],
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
  return (
    <div className="mx-auto max-w-4xl px-4 py-16 sm:px-6">
      <p className="text-sm font-semibold uppercase tracking-wide text-emerald-400">
        API simple · Sin custodiar claves de IA
      </p>
      <h1 className="mt-2 text-4xl font-bold tracking-tight text-white">
        Documentación de la API
      </h1>
      <p className="mt-4 max-w-2xl text-slate-400">
        Extrae texto de PDFs (digitales o escaneados) e imágenes, oculta los datos sensibles y
        devuelve <code className="rounded bg-slate-800 px-1.5 py-0.5 text-emerald-300">redacted_text</code>{" "}
        junto con <code className="rounded bg-slate-800 px-1.5 py-0.5 text-emerald-300">mapping</code>.
        Tú llamas a tu LLM con tu propia cuenta y restauras los datos en tu lado.
      </p>

      <div className="mt-6 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4 text-sm text-slate-300">
        <strong className="text-emerald-300">Despliegue en tu infraestructura:</strong> si no quieres
        que ningún documento salga de tu red ni pase por un servidor externo, despliega{" "}
        <code className="text-slate-200">privacy-proxy/</code> en tu propia VPC o Docker on-premise.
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
            Acepta un PDF o imagen (<code className="text-slate-300">PNG</code>,{" "}
            <code className="text-slate-300">JPEG</code>,{" "}
            <code className="text-slate-300">WEBP</code>,{" "}
            <code className="text-slate-300">TIFF</code>,{" "}
            <code className="text-slate-300">BMP</code>). Ejecuta PyMuPDF + OCR local, sustituye la
            PII por etiquetas deterministas y devuelve el texto anonimizado + la tabla{" "}
            <code className="text-slate-300">mapping</code>.
          </p>
          <div className="mt-5 space-y-4">
            <Block title="Flujo completo en Python (10 líneas)" code={PYTHON_MAIN} />
            <Block title="cURL" code={CURL_REDACT} />
            <Block title="Response 200" code={RESP_REDACT} />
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
            Devuelve el historial de recibos de auditoría sin PII (<code className="text-slate-300">audit_id</code>,{" "}
            <code className="text-slate-300">document_sha256</code>, entidades ocultadas por tipo y
            tiempos de proceso).
          </p>
          <div className="mt-5">
            <Block title="Request" code={CURL_AUDIT} />
          </div>
        </section>

        <section>
          <h2 className="text-2xl font-bold text-white">Entidades españolas y europeas cubiertas</h2>
          <div className="mt-5 overflow-x-auto rounded-xl border border-slate-800">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-900/80 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-4 py-3">Tipo</th>
                  <th className="px-4 py-3">Cobertura</th>
                  <th className="px-4 py-3">Validación</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 text-slate-300">
                {ENTITIES.map(([type, desc, validation]) => (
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
