"use client";

import { useState } from "react";

const FAQS = [
  {
    q: "¿Qué pasa si el LLM inventa o modifica un token?",
    a: "La rehidratación solo sustituye los tokens que existen en el vault de la sesión. Si el modelo altera un marcador (p. ej. [DNI_9] inexistente), se deja intacto y el campo tokens_replaced delata cuántos se restauraron. Además, los tokens son cortos y semánticos, así que los LLM rara vez los modifican.",
  },
  {
    q: "¿Cuánto tiempo se guardan los datos originales?",
    a: "Por defecto 15 minutos (TTL configurable en el vault). El mapa token→original vive cifrado con AES-256-GCM en Redis y caduca automáticamente. Con burn_after_reading se destruye en el instante en que rehidratas la respuesta. Zero-Data Retention real.",
  },
  {
    q: "¿Cumple el RGPD?",
    a: "Privacy Proxy está diseñado para el RGPD: el PII nunca llega a tu proveedor de LLM en claro, no hay persistencia en disco, las claves de API se hashean para logs y metering, y todo el tratamiento queda registrado en auditoría sin valores sensibles. Aun así, deberás firmar tu DPA y evaluar tu caso concreto.",
  },
  {
    q: "¿Qué precisión tiene la detección?",
    a: "DNI, NIE, CIF, IBAN y CCC se validan con su dígito de control real (módulo 23, suma posicional, mod-97, doble mod-11), lo que elimina prácticamente los falsos positivos en identificadores. PERSON y LOCATION usan modelos spaCy (es/en) en la API completa; en esta demo web se usa una heurística ligera equivalente.",
  },
  {
    q: "¿Puedo desplegarlo en mi propia infraestructura?",
    a: "Sí. El backend completo (FastAPI + Presidio + Redis) se levanta con un docker compose up, en tu VPC u on-premise, con tu propia clave AES gestionada vía KMS si lo necesitas. Sin Redis externo, arranca con fakeredis para desarrollo.",
  },
  {
    q: "¿Cómo se cobra el servicio?",
    a: "Cada llamada registra un evento de uso (api_key_id, endpoint, páginas, caracteres, entidades y ms de proceso) en logs JSON y contadores por API key en Redis. La interfaz MeteringBackend está lista para enchufar Stripe Metered Billing o tu base de datos sin tocar los endpoints.",
  },
];

export function Faq() {
  const [open, setOpen] = useState<number | null>(0);

  return (
    <div className="mx-auto mt-12 max-w-3xl space-y-3">
      {FAQS.map((faq, index) => {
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