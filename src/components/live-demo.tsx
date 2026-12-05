"use client";

import { useState } from "react";
import { ENTITY_COLORS } from "@/lib/entities";

type DemoDoc = {
  id: string;
  label: string;
  filename: string;
  originalParts: Array<{ text: string; type?: string; token?: string }>;
  redactedText: string;
  mapping: Record<string, { value: string; type: string }>;
  aiTemplate: string;
};

const EXAMPLES: DemoDoc[] = [
  {
    id: "nota_simple",
    label: "Nota Simple",
    filename: "nota_simple_ejemplo.pdf",
    originalParts: [
      { text: "REGISTRO DE LA PROPIEDAD · FINCA Nº 41820\n" },
      { text: "SOLICITANTE: " },
      { text: "Ana Ejemplo Ruiz", type: "PERSON", token: "[PERSON_1]" },
      { text: "\nDNI: " },
      { text: "12345678Z", type: "ES_DNI", token: "[DNI_1]" },
      { text: "\nTITULAR: " },
      { text: "Carlos Prueba López", type: "PERSON", token: "[PERSON_2]" },
      { text: " (N.I.F. " },
      { text: "53.738.690-H", type: "ES_DNI", token: "[DNI_2]" },
      { text: ") · 100% pleno dominio\nUbicación: " },
      { text: "Calle Mayor 14, 28013 Madrid", type: "LOCATION", token: "[LOC_1]" },
      { text: "\nCargas: Hipoteca principal de 19.382,64 €." },
    ],
    redactedText: `REGISTRO DE LA PROPIEDAD · FINCA Nº 41820
SOLICITANTE: [PERSON_1]
DNI: [DNI_1]
TITULAR: [PERSON_2] (N.I.F. [DNI_2]) · 100% pleno dominio
Ubicación: [LOC_1]
Cargas: Hipoteca principal de 19.382,64 €.`,
    mapping: {
      "[PERSON_1]": { value: "Ana Ejemplo Ruiz", type: "PERSON" },
      "[DNI_1]": { value: "12345678Z", type: "ES_DNI" },
      "[PERSON_2]": { value: "Carlos Prueba López", type: "PERSON" },
      "[DNI_2]": { value: "53.738.690-H", type: "ES_DNI" },
      "[LOC_1]": { value: "Calle Mayor 14, 28013 Madrid", type: "LOCATION" },
    },
    aiTemplate: `{
  "finca": "41820",
  "solicitante": "[PERSON_1]",
  "dni_solicitante": "[DNI_1]",
  "titular": "[PERSON_2]",
  "nif_titular": "[DNI_2]",
  "ubicacion": "[LOC_1]",
  "hipoteca_principal": "19.382,64 €"
}`,
  },
  {
    id: "factura",
    label: "Factura",
    filename: "factura_ficticia.jpg",
    originalParts: [
      { text: "FACTURA Nº F-2026-0194 · Fecha: 18/11/2026\n" },
      { text: "EMISOR: Servicios Demo S.L. · CIF " },
      { text: "A46103834", type: "ES_CIF", token: "[CIF_1]" },
      { text: "\nCLIENTE: " },
      { text: "Laura Modelo Sanz", type: "PERSON", token: "[PERSON_1]" },
      { text: " · DNI " },
      { text: "12345678Z", type: "ES_DNI", token: "[DNI_1]" },
      { text: "\nEmail: " },
      { text: "laura@ejemplo.es", type: "EMAIL", token: "[EMAIL_1]" },
      { text: "\nBase: 2.400,00 € · IVA 21%: 504,00 € · TOTAL: 2.904,00 €\nIBAN pago: " },
      { text: "ES47 2100 0413 1800 0218 0002", type: "EU_IBAN", token: "[IBAN_1]" },
    ],
    redactedText: `FACTURA Nº F-2026-0194 · Fecha: 18/11/2026
EMISOR: Servicios Demo S.L. · CIF [CIF_1]
CLIENTE: [PERSON_1] · DNI [DNI_1]
Email: [EMAIL_1]
Base: 2.400,00 € · IVA 21%: 504,00 € · TOTAL: 2.904,00 €
IBAN pago: [IBAN_1]`,
    mapping: {
      "[CIF_1]": { value: "A46103834", type: "ES_CIF" },
      "[PERSON_1]": { value: "Laura Modelo Sanz", type: "PERSON" },
      "[DNI_1]": { value: "12345678Z", type: "ES_DNI" },
      "[EMAIL_1]": { value: "laura@ejemplo.es", type: "EMAIL" },
      "[IBAN_1]": { value: "ES47 2100 0413 1800 0218 0002", type: "EU_IBAN" },
    },
    aiTemplate: `{
  "numero_factura": "F-2026-0194",
  "emisor_cif": "[CIF_1]",
  "cliente": "[PERSON_1]",
  "cliente_dni": "[DNI_1]",
  "email": "[EMAIL_1]",
  "total": "2.904,00 €",
  "iban_pago": "[IBAN_1]"
}`,
  },
  {
    id: "nomina",
    label: "Nómina",
    filename: "nomina_ejemplo.pdf",
    originalParts: [
      { text: "RECIBO DE SALARIOS · Periodo: Noviembre 2026\n" },
      { text: "EMPRESA: TecnoEjemplo S.A. · CIF " },
      { text: "A28117315", type: "ES_CIF", token: "[CIF_1]" },
      { text: "\nTRABAJADOR: " },
      { text: "David Muestra Gil", type: "PERSON", token: "[PERSON_1]" },
      { text: " · NIE " },
      { text: "X1234567L", type: "ES_NIE", token: "[NIE_1]" },
      { text: "\nTotal devengado: 3.150,00 € · Líquido a percibir: 2.418,60 €\nCuenta abono: " },
      { text: "ES47 2100 0413 1800 0218 0002", type: "EU_IBAN", token: "[IBAN_1]" },
    ],
    redactedText: `RECIBO DE SALARIOS · Periodo: Noviembre 2026
EMPRESA: TecnoEjemplo S.A. · CIF [CIF_1]
TRABAJADOR: [PERSON_1] · NIE [NIE_1]
Total devengado: 3.150,00 € · Líquido a percibir: 2.418,60 €
Cuenta abono: [IBAN_1]`,
    mapping: {
      "[CIF_1]": { value: "A28117315", type: "ES_CIF" },
      "[PERSON_1]": { value: "David Muestra Gil", type: "PERSON" },
      "[NIE_1]": { value: "X1234567L", type: "ES_NIE" },
      "[IBAN_1]": { value: "ES47 2100 0413 1800 0218 0002", type: "EU_IBAN" },
    },
    aiTemplate: `{
  "periodo": "Noviembre 2026",
  "empresa_cif": "[CIF_1]",
  "trabajador": "[PERSON_1]",
  "nie": "[NIE_1]",
  "bruto": "3.150,00 €",
  "liquido": "2.418,60 €",
  "iban_abono": "[IBAN_1]"
}`,
  },
];

const TOKEN_SPLIT_RE = /(\[[A-Z]+_\d+\])/g;

function RenderTokens({
  text,
  mapping,
}: {
  text: string;
  mapping: Record<string, { value: string; type: string }>;
}) {
  return (
    <>
      {text.split(TOKEN_SPLIT_RE).map((part, i) => {
        const entry = mapping[part];
        if (!entry) return <span key={i}>{part}</span>;
        const color = ENTITY_COLORS[entry.type] ?? "#34d399";
        return (
          <span
            key={i}
            className="mx-px rounded px-1.5 py-px font-mono font-semibold"
            style={{
              backgroundColor: `${color}26`,
              color,
              border: `1px solid ${color}55`,
            }}
          >
            {part}
          </span>
        );
      })}
    </>
  );
}

export function LiveDemo() {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [decrypted, setDecrypted] = useState(false);
  const [showTable, setShowTable] = useState(false);

  const doc = EXAMPLES[selectedIdx];

  const restoredResult = Object.entries(doc.mapping).reduce(
    (acc, [token, info]) => acc.replaceAll(token, info.value),
    doc.aiTemplate,
  );

  return (
    <div id="demo" className="scroll-mt-20">
      {/* Selector de ejemplo ficticio */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Ejemplo ficticio:
          </span>
          {EXAMPLES.map((item, idx) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setSelectedIdx(idx);
                setDecrypted(false);
              }}
              className={`rounded-xl border px-3.5 py-1.5 text-xs font-semibold transition ${
                selectedIdx === idx
                  ? "border-emerald-500/60 bg-emerald-500 text-slate-950"
                  : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-600 hover:text-white"
              }`}
            >
              📄 {item.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={() => setShowTable((v) => !v)}
          className="text-xs text-slate-400 underline-offset-4 hover:text-emerald-300 hover:underline"
        >
          {showTable ? "Ocultar tabla de equivalencias" : "Ver tabla de equivalencias (mapping)"}
        </button>
      </div>

      {/* 3 columnas: Tu documento | Lo que ve la IA | Tu resultado */}
      <div className="grid gap-4 lg:grid-cols-3">
        {/* Columna 1: Tu documento */}
        <div className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-rose-300">
                1 · Tu documento
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">{doc.filename}</p>
            </div>
            <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-rose-300">
              Con PII real
            </span>
          </div>

          <div className="mt-4 flex-1 whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-[12px] leading-relaxed text-slate-200">
            {doc.originalParts.map((part, idx) => {
              if (!part.type) return <span key={idx}>{part.text}</span>;
              const color = ENTITY_COLORS[part.type] ?? "#fb7185";
              return (
                <span
                  key={idx}
                  title={`Se ocultará como ${part.token}`}
                  className="rounded px-1 py-px font-semibold text-white"
                  style={{
                    backgroundColor: `${color}30`,
                    borderBottom: `2px solid ${color}`,
                  }}
                >
                  {part.text}
                </span>
              );
            })}
          </div>
          <p className="mt-3 text-[11px] text-slate-500">
            Extraemos el texto del PDF o imagen y detectamos {Object.keys(doc.mapping).length} datos
            sensibles.
          </p>
        </div>

        {/* Columna 2: Lo que ve la IA */}
        <div className="flex flex-col rounded-2xl border border-sky-500/30 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-sky-300">
                2 · Lo que ve la IA
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                Claude · GPT · Gemini · Ollama
              </p>
            </div>
            <span className="rounded-full bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-sky-300">
              0 datos reales
            </span>
          </div>

          <div className="mt-4 flex-1 whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-[12px] leading-relaxed text-slate-300">
            <RenderTokens text={doc.redactedText} mapping={doc.mapping} />
          </div>
          <p className="mt-3 text-[11px] text-slate-500">
            Envías solo este texto a tu modelo habitual. Tu API key de IA nunca pasa por nosotros.
          </p>
        </div>

        {/* Columna 3: Tu resultado */}
        <div
          className={`flex flex-col rounded-2xl border p-5 transition ${
            decrypted
              ? "border-emerald-500/60 bg-emerald-500/5"
              : "border-slate-800 bg-slate-900/70"
          }`}
        >
          <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-emerald-400">
                3 · Tu resultado
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                {decrypted ? "Datos restaurados en local" : "Respuesta de la IA con etiquetas"}
              </p>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                decrypted
                  ? "bg-emerald-500/20 text-emerald-300"
                  : "bg-slate-800 text-slate-300"
              }`}
            >
              {decrypted ? "🔓 Desencriptado" : "🔒 Protegido"}
            </span>
          </div>

          <pre className="mt-4 flex-1 overflow-x-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-[12px] leading-relaxed text-emerald-200">
            {decrypted ? (
              restoredResult
            ) : (
              <RenderTokens text={doc.aiTemplate} mapping={doc.mapping} />
            )}
          </pre>

          <button
            type="button"
            onClick={() => setDecrypted((v) => !v)}
            className={`mt-4 w-full rounded-xl px-4 py-2.5 text-xs font-bold transition ${
              decrypted
                ? "border border-slate-700 bg-slate-950 text-slate-200 hover:border-slate-500"
                : "bg-emerald-500 text-slate-950 shadow-lg shadow-emerald-500/25 hover:bg-emerald-400"
            }`}
          >
            {decrypted
              ? "🔒 Volver a ver con etiquetas"
              : "🔑 Aplicar clave de desencriptación"}
          </button>
        </div>
      </div>

      {/* Tabla de equivalencias opcional */}
      {showTable && (
        <div className="mt-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Tabla de equivalencias (<code className="text-emerald-300">mapping</code>) — se queda en
            tu lado y nunca viaja al LLM
          </p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {Object.entries(doc.mapping).map(([token, info]) => (
              <div
                key={token}
                className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 font-mono text-xs"
              >
                <span style={{ color: ENTITY_COLORS[info.type] ?? "#34d399" }}>{token}</span>
                <span className="text-slate-600">→</span>
                <span className="truncate text-slate-200">{info.value}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
