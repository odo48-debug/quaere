"use client";

import Link from "next/link";
import { LiveDemo } from "@/components/live-demo";
import { Faq } from "@/components/faq";
import { useLocale } from "@/lib/i18n";

const PYTHON_SNIPPET_ES = `import httpx

with open("nota_simple.pdf", "rb") as f:
    r = httpx.post(
        "http://localhost:8000/v1/redact",
        headers={"X-API-Key": "tu-clave"},
        files={"file": ("nota_simple.pdf", f, "application/pdf")},
        data={"language": "es"},
        timeout=60,
    )
r.raise_for_status()
data = r.json()

texto = data["redacted_text"]   # "Titular: [PERSON_1], DNI [DNI_1]..."
tabla = data["mapping"]         # {"[PERSON_1]": "Ana Ejemplo", ...} nunca va al LLM

respuesta = mi_llm(texto)       # tu función, tu modelo, tu cuenta

for etiqueta, valor in tabla.items():
    respuesta = respuesta.replace(etiqueta, valor)`;

const PYTHON_SNIPPET_EN = `import httpx

with open("w9_form.pdf", "rb") as f:
    r = httpx.post(
        "http://localhost:8000/v1/redact",
        headers={"X-API-Key": "your-api-key"},
        files={"file": ("w9_form.pdf", f, "application/pdf")},
        data={"language": "en"},
        timeout=60,
    )
r.raise_for_status()
data = r.json()

clean_text = data["redacted_text"]  # "Taxpayer: [PERSON_1], SSN [SSN_1]..."
mapping = data["mapping"]           # {"[PERSON_1]": "Michael R. Carter", ...} stays local

reply = call_my_llm(clean_text)     # your function, your LLM, your own API key

for token, real_value in mapping.items():
    reply = reply.replace(token, real_value)`;

const ADVANTAGES_ES = [
  {
    icon: "🔌",
    title: "Sirve con cualquier modelo",
    body: "Claude, GPT, Gemini, Mistral o tu modelo local. Tú llamas a tu LLM con tu propia cuenta y sin pasar claves ajenas por terceros.",
  },
  {
    icon: "🛡️",
    title: "Validadores oficiales ES, UE y EE. UU.",
    body: "PyMuPDF + OCR local para PDFs e imágenes, con verificación matemática de DNI, NIE, CIF, IBAN, CCC, SSN, EIN, ITIN y ABA Routing.",
  },
  {
    icon: "🏠",
    title: "En tu propia infraestructura o nube",
    body: "Despliega Privacy Proxy en tu VPC / Docker on-premise para cumplir RGPD, HIPAA y SOC 2 sin que ningún documento salga de tu red.",
  },
];

const ADVANTAGES_EN = [
  {
    icon: "🔌",
    title: "Works with any LLM",
    body: "Claude, GPT, Gemini, Bedrock, Vertex, or local models. Call your LLM directly with your own account—we never touch your LLM keys.",
  },
  {
    icon: "🇺🇸",
    title: "Built for US & EU documents",
    body: "PyMuPDF + local OCR for PDFs and scans, with mathematical checksum validation for SSN, EIN, ITIN, ABA Routing, Credit Cards, and IBAN/DNI.",
  },
  {
    icon: "🏠",
    title: "Self-host in your VPC or cloud",
    body: "Deploy Privacy Proxy inside your AWS/GCP/Azure VPC via Docker for strict HIPAA, SOC 2, GLBA, and GDPR Zero-Data Retention.",
  },
];

export default function HomePage() {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const advantages = isEn ? ADVANTAGES_EN : ADVANTAGES_ES;
  const pythonSnippet = isEn ? PYTHON_SNIPPET_EN : PYTHON_SNIPPET_ES;

  return (
    <div>
      {/* ---------------------------------------------------- Hero + Demo 3 columnas */}
      <section className="relative overflow-hidden">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_45%_at_50%_0%,rgba(16,185,129,0.14),transparent)]"
        />
        <div className="mx-auto max-w-6xl px-4 pb-16 pt-14 sm:px-6 lg:pt-20">
          <div className="mx-auto max-w-3xl text-center">
            <h1 className="text-[clamp(2rem,4.6vw,3.3rem)] font-bold leading-[1.1] tracking-tight text-white">
              {isEn
                ? "Analyze and extract document data with AI "
                : "Analiza y extrae datos de documentos con IA "}
              <span className="bg-gradient-to-r from-emerald-400 to-teal-300 bg-clip-text text-transparent">
                {isEn
                  ? "without exposing sensitive PII to the model"
                  : "sin que el modelo vea los datos sensibles"}
              </span>
            </h1>
            <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-slate-400 sm:text-lg">
              {isEn
                ? "We extract text from your PDFs and images, mask PII with reversible placeholders, and return the lookup table so you can call any LLM and restore real values on your side."
                : "Extraemos el texto de tus PDFs e imágenes, ocultamos la PII con etiquetas reversibles y te devolvemos la tabla de equivalencias para que llames al LLM que quieras y restaures los datos en tu lado."}
            </p>
            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <a
                href="#demo"
                className="rounded-xl bg-emerald-500 px-6 py-3 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/25 transition hover:bg-emerald-400"
              >
                {isEn ? "Try with an example" : "Probar con un ejemplo"}
              </a>
              <Link
                href="/extract"
                className="rounded-xl border border-slate-700 bg-slate-900/70 px-6 py-3 text-sm font-semibold text-slate-200 transition hover:border-slate-500 hover:text-white"
              >
                {isEn ? "Upload a real PDF or image →" : "Subir un PDF o imagen real →"}
              </Link>
            </div>
          </div>

          {/* Demo interactiva en 3 columnas en la pantalla de inicio */}
          <div className="mt-12">
            <LiveDemo />
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------- Integración en 10 líneas */}
      <section className="border-t border-slate-800/70 bg-slate-900/30 py-16">
        <div className="mx-auto max-w-5xl px-4 sm:px-6">
          <div className="grid items-center gap-8 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <p className="text-xs font-semibold uppercase tracking-widest text-emerald-400">
                {isEn
                  ? "10 lines of code · Zero LLM key custody"
                  : "10 líneas de código · Sin custodiar tu clave de IA"}
              </p>
              <h2 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                {isEn ? "Extract and mask. Nothing else." : "Extraer y ocultar. Nada más."}
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-slate-400">
                {isEn ? (
                  <>
                    Send your PDF or image to{" "}
                    <code className="text-emerald-300">POST /v1/redact</code>, pass only{" "}
                    <code className="text-slate-200">redacted_text</code> to your preferred LLM, and
                    restore placeholders locally using <code className="text-slate-200">mapping</code>.
                  </>
                ) : (
                  <>
                    Envía el PDF o imagen a{" "}
                    <code className="text-emerald-300">POST /v1/redact</code>, pasa solo{" "}
                    <code className="text-slate-200">redacted_text</code> a tu LLM habitual y
                    sustituye las etiquetas con <code className="text-slate-200">mapping</code> en tu
                    propio código.
                  </>
                )}
              </p>
              <p className="mt-3 text-xs leading-relaxed text-slate-500">
                {isEn
                  ? "Don't want even our API to see the file? Deploy the container inside your own VPC / on-prem Docker in under a minute."
                  : "¿No quieres que ni siquiera nuestra API vea el archivo? Despliega el contenedor en tu propia VPC / Docker on-premise en un minuto."}
              </p>
              <div className="mt-6 flex gap-3">
                <Link
                  href="/docs"
                  className="rounded-xl border border-slate-700 bg-slate-950 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-emerald-500/60 hover:text-emerald-300"
                >
                  {isEn ? "View API documentation →" : "Ver documentación API →"}
                </Link>
              </div>
            </div>

            <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 lg:col-span-7">
              <div className="border-b border-slate-800 px-4 py-2.5 text-xs font-semibold text-slate-400">
                Python · POST /v1/redact
              </div>
              <pre className="overflow-x-auto p-4 font-mono text-[12px] leading-relaxed text-emerald-200">
                <code>{pythonSnippet}</code>
              </pre>
            </div>
          </div>

          <div className="mt-12 grid gap-5 md:grid-cols-3">
            {advantages.map((item) => (
              <div
                key={item.title}
                className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5"
              >
                <span className="text-2xl">{item.icon}</span>
                <h3 className="mt-3 text-base font-semibold text-white">{item.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-400">{item.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------- FAQ */}
      <section className="border-t border-slate-800/70 py-16">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <h2 className="text-center text-2xl font-bold tracking-tight text-white sm:text-3xl">
            {isEn ? "Frequently asked questions" : "Preguntas frecuentes"}
          </h2>
          <Faq />
        </div>
      </section>
    </div>
  );
}
