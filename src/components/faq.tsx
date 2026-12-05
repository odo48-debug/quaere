"use client";

import { useState } from "react";
import { useLocale } from "@/lib/i18n";

const FAQS_ES = [
  {
    q: "¿Qué pasa si el LLM inventa o modifica un token?",
    a: "La rehidratación solo sustituye los tokens que existen en tu tabla de equivalencias (mapping). Si el modelo altera un marcador (p. ej. [DNI_9] inexistente), se deja intacto sin corromper datos. Además, los marcadores son cortos y semánticos, por lo que los LLM los respetan con altísima fidelidad.",
  },
  {
    q: "¿Cuánto tiempo se guardan los datos originales?",
    a: "En el flujo principal POST /v1/redact somos 100% stateless: procesamos en memoria y no guardamos nada (Zero-Data Retention). En los endpoints con sesión (/v1/redact/pdf + /v1/rehydrate), el mapa vive cifrado con AES-256-GCM en Redis con TTL de 15 min y se destruye al instante con burn_after_reading.",
  },
  {
    q: "¿Cumple el RGPD, HIPAA y SOC 2?",
    a: "Privacy Proxy está diseñado para arquitecturas sujetas a RGPD, HIPAA, GLBA y SOC 2: ningún dato identificativo llega al proveedor de IA, no hay persistencia en disco, las claves de API se hashean con SHA-256 y cada operación genera un recibo de auditoría sin valores sensibles.",
  },
  {
    q: "¿Qué precisión tienen los validadores en España y EE. UU.?",
    a: "Los identificadores se verifican matemáticamente: DNI/NIE (módulo 23), CIF (suma posicional), IBAN (mod-97), CCC (doble mod-11), tarjetas (Luhn), SSN e ITIN (reglas oficiales SSA/IRS), EIN (prefijos de campus IRS) y ABA Routing (checksum oficial mod-10).",
  },
  {
    q: "¿Puedo desplegarlo en mi propia infraestructura?",
    a: "Sí. Todo el stack (FastAPI + OCR local + Redis) arranca con un docker compose up dentro de tu VPC u on-premise para que los documentos no salgan jamás del perímetro de tu empresa.",
  },
  {
    q: "¿Necesito compartir mi API key de OpenAI o Anthropic?",
    a: "No. Con POST /v1/redact recibes el texto con etiquetas y el diccionario mapping para llamar tú mismo a tu modelo desde tu backend con tu propia clave.",
  },
];

const FAQS_EN = [
  {
    q: "What happens if the LLM hallucinates or alters a placeholder?",
    a: "Rehydration only replaces exact tokens present in your lookup table (mapping). If the model invents or alters a tag (e.g. a non-existent [SSN_9]), it remains untouched rather than corrupting output. Because placeholders like [PERSON_1] and [SSN_1] are short and semantic, modern LLMs preserve them reliably.",
  },
  {
    q: "How long is original PII stored?",
    a: "On our primary POST /v1/redact endpoint, storage is 0 seconds—100% stateless in-memory processing with Zero-Data Retention. For stateful vault flows (/v1/redact/text + /v1/rehydrate), the AES-256-GCM encrypted mapping expires in 15 minutes or burns immediately via burn_after_reading.",
  },
  {
    q: "Does it support HIPAA, SOC 2, GLBA, and GDPR workflows?",
    a: "Yes. Privacy Proxy ensures raw PHI/PII never reaches third-party LLM providers, writes zero document content to disk, hashes API keys with SHA-256, and emits verifiable zero-PII audit receipts with document SHA-256 hashes.",
  },
  {
    q: "How accurate is US and EU identifier detection?",
    a: "Identifiers are validated mathematically to eliminate false positives: US SSN (SSA area/group/serial rules), IRS ITIN & EIN campus prefixes, US ABA Routing numbers (official 3-7-1 mod-10 checksum), Credit Cards (Luhn), EU IBAN (mod-97), and Spanish DNI/NIE/CIF.",
  },
  {
    q: "Can I self-host inside my own AWS / GCP / Azure VPC?",
    a: "Yes. The entire stack (FastAPI + local ONNX OCR + Redis) runs via a single docker compose up inside your private VPC or on-prem cluster so sensitive PDFs never leave your network boundary.",
  },
  {
    q: "Do I have to share my OpenAI, Anthropic, or Bedrock API keys?",
    a: "Never. POST /v1/redact returns redacted_text and mapping directly to your backend—you call your own LLM with your existing enterprise credentials and restore placeholders locally.",
  },
];

export function Faq() {
  const { locale } = useLocale();
  const faqs = locale === "en" ? FAQS_EN : FAQS_ES;
  const [open, setOpen] = useState<number | null>(0);

  return (
    <div className="mx-auto mt-12 max-w-3xl space-y-3">
      {faqs.map((faq, index) => {
        const isOpen = open === index;
        return (
          <div
            key={faq.q}
            className={`rounded-2xl border transition ${
              isOpen ? "border-emerald-500/40 bg-slate-900/70" : "border-slate-800 bg-slate-900/40"
            }`}
          >
            <button
              onClick={() => setOpen(isOpen ? null : index)}
              className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
              aria-expanded={isOpen}
            >
              <span className="font-medium text-slate-100">{faq.q}</span>
              <span
                className={`shrink-0 text-emerald-400 transition-transform ${isOpen ? "rotate-45" : ""}`}
              >
                +
              </span>
            </button>
            {isOpen && (
              <p className="px-5 pb-5 text-sm leading-relaxed text-slate-400">{faq.a}</p>
            )}
          </div>
        );
      })}
    </div>
  );
}
