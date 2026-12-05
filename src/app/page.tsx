import Link from "next/link";
import { LiveDemo } from "@/components/live-demo";
import { Faq } from "@/components/faq";

const PYTHON_SNIPPET = `import httpx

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

respuesta = mi_llm(texto)       # tu función, tu modelo, tu cuenta

for etiqueta, valor in tabla.items():
    respuesta = respuesta.replace(etiqueta, valor)`;

const ADVANTAGES = [
  {
    icon: "🔌",
    title: "Sirve con cualquier modelo",
    body: "Claude, GPT, Gemini, Mistral o tu modelo local. Tú llamas a tu LLM con tu propia cuenta y sin pasar claves ajenas por terceros.",
  },
  {
    icon: "🇪🇸",
    title: "Especializado en documentos españoles",
    body: "PyMuPDF + OCR local para PDFs e imágenes, con validación real de dígito de control para DNI, NIE, CIF, IBAN y CCC más detección de personas y direcciones.",
  },
  {
    icon: "🏠",
    title: "En tu propia infraestructura o navegador",
    body: "Despliega Privacy Proxy en tu VPC / Docker on-premise para que ningún documento sensible salga jamás de tu red.",
  },
];

export default function HomePage() {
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
              Analiza y extrae datos de documentos con IA{" "}
              <span className="bg-gradient-to-r from-emerald-400 to-teal-300 bg-clip-text text-transparent">
                sin que el modelo vea los datos sensibles
              </span>
            </h1>
            <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-slate-400 sm:text-lg">
              Extraemos el texto de tus PDFs e imágenes, ocultamos la PII con etiquetas reversibles
              y te devolvemos la tabla de equivalencias para que llames al LLM que quieras y
              restaures los datos en tu lado.
            </p>
            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <a
                href="#demo"
                className="rounded-xl bg-emerald-500 px-6 py-3 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/25 transition hover:bg-emerald-400"
              >
                Probar con un ejemplo
              </a>
              <Link
                href="/extract"
                className="rounded-xl border border-slate-700 bg-slate-900/70 px-6 py-3 text-sm font-semibold text-slate-200 transition hover:border-slate-500 hover:text-white"
              >
                Subir un PDF o imagen real →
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
                10 líneas de código · Sin custodiar tu clave de IA
              </p>
              <h2 className="mt-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                Extraer y ocultar. Nada más.
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-slate-400">
                Envía el PDF o imagen a <code className="text-emerald-300">POST /v1/redact</code>,
                pasa solo <code className="text-slate-200">redacted_text</code> a tu LLM habitual y
                sustituye las etiquetas con <code className="text-slate-200">mapping</code> en tu
                propio código.
              </p>
              <p className="mt-3 text-xs leading-relaxed text-slate-500">
                ¿No quieres que ni siquiera nuestra API vea el archivo? Despliega el contenedor en
                tu propia VPC / Docker on-premise en un minuto.
              </p>
              <div className="mt-6 flex gap-3">
                <Link
                  href="/docs"
                  className="rounded-xl border border-slate-700 bg-slate-950 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-emerald-500/60 hover:text-emerald-300"
                >
                  Ver documentación API →
                </Link>
              </div>
            </div>

            <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 lg:col-span-7">
              <div className="border-b border-slate-800 px-4 py-2.5 text-xs font-semibold text-slate-400">
                Python · POST /v1/redact
              </div>
              <pre className="overflow-x-auto p-4 font-mono text-[12px] leading-relaxed text-emerald-200">
                <code>{PYTHON_SNIPPET}</code>
              </pre>
            </div>
          </div>

          <div className="mt-12 grid gap-5 md:grid-cols-3">
            {ADVANTAGES.map((item) => (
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
            Preguntas frecuentes
          </h2>
          <Faq />
        </div>
      </section>
    </div>
  );
}
