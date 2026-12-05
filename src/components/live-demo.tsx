"use client";

import { useMemo, useState } from "react";
import { ENTITY_COLORS } from "@/lib/entities";
import { RedactedDocument } from "@/components/redacted-document";
import { useLocale } from "@/lib/i18n";

type DemoDoc = {
  id: string;
  label: string;
  filename: string;
  originalParts: Array<{ text: string; type?: string; token?: string }>;
  redactedText: string;
  mapping: Record<string, { value: string; type: string }>;
  aiTemplate: string;
};

const EXAMPLES_ES: DemoDoc[] = [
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

const EXAMPLES_EN: DemoDoc[] = [
  {
    id: "w9",
    label: "IRS Form W-9",
    filename: "w9_contractor_sample.pdf",
    originalParts: [
      { text: "FORM W-9 · REQUEST FOR TAXPAYER ID (REV. 2026)\n" },
      { text: "Taxpayer Name: " },
      { text: "Michael R. Carter", type: "PERSON", token: "[PERSON_1]" },
      { text: "\nBusiness Name: Horizon Cloud Analytics LLC\nAddress: " },
      {
        text: "742 Evergreen Terrace, Suite 200, Austin, TX 78701",
        type: "LOCATION",
        token: "[LOC_1]",
      },
      { text: "\nSSN: " },
      { text: "123-45-6789", type: "US_SSN", token: "[SSN_1]" },
      { text: " · Employer EIN: " },
      { text: "94-1687665", type: "US_EIN", token: "[EIN_1]" },
      { text: "\nContact: " },
      { text: "m.carter@horizoncloud.io", type: "EMAIL", token: "[EMAIL_1]" },
    ],
    redactedText: `FORM W-9 · REQUEST FOR TAXPAYER ID (REV. 2026)
Taxpayer Name: [PERSON_1]
Business Name: Horizon Cloud Analytics LLC
Address: [LOC_1]
SSN: [SSN_1] · Employer EIN: [EIN_1]
Contact: [EMAIL_1]`,
    mapping: {
      "[PERSON_1]": { value: "Michael R. Carter", type: "PERSON" },
      "[LOC_1]": {
        value: "742 Evergreen Terrace, Suite 200, Austin, TX 78701",
        type: "LOCATION",
      },
      "[SSN_1]": { value: "123-45-6789", type: "US_SSN" },
      "[EIN_1]": { value: "94-1687665", type: "US_EIN" },
      "[EMAIL_1]": { value: "m.carter@horizoncloud.io", type: "EMAIL" },
    },
    aiTemplate: `{
  "form_type": "IRS W-9",
  "taxpayer_name": "[PERSON_1]",
  "business_name": "Horizon Cloud Analytics LLC",
  "address": "[LOC_1]",
  "ssn": "[SSN_1]",
  "ein": "[EIN_1]",
  "email": "[EMAIL_1]"
}`,
  },
  {
    id: "us_invoice",
    label: "US ACH Invoice",
    filename: "ach_vendor_invoice.png",
    originalParts: [
      { text: "INVOICE #INV-2026-0842 · Date: 11/18/2026\n" },
      { text: "VENDOR: Apex Cloud Systems Inc. · EIN " },
      { text: "12-3456789", type: "US_EIN", token: "[EIN_1]" },
      { text: "\nBILL TO: " },
      { text: "Sarah J. Jenkins", type: "PERSON", token: "[PERSON_1]" },
      { text: " · Phone " },
      { text: "(415) 555-0198", type: "US_PHONE", token: "[PHONE_1]" },
      { text: "\nEmail: " },
      { text: "s.jenkins@northstarhealth.org", type: "EMAIL", token: "[EMAIL_1]" },
      { text: "\nSubtotal: $8,400.00 · Tax: $693.00 · TOTAL: $9,093.00\nACH ABA Routing: " },
      { text: "021000021", type: "US_ABA_ROUTING", token: "[ROUTING_1]" },
    ],
    redactedText: `INVOICE #INV-2026-0842 · Date: 11/18/2026
VENDOR: Apex Cloud Systems Inc. · EIN [EIN_1]
BILL TO: [PERSON_1] · Phone [PHONE_1]
Email: [EMAIL_1]
Subtotal: $8,400.00 · Tax: $693.00 · TOTAL: $9,093.00
ACH ABA Routing: [ROUTING_1]`,
    mapping: {
      "[EIN_1]": { value: "12-3456789", type: "US_EIN" },
      "[PERSON_1]": { value: "Sarah J. Jenkins", type: "PERSON" },
      "[PHONE_1]": { value: "(415) 555-0198", type: "US_PHONE" },
      "[EMAIL_1]": { value: "s.jenkins@northstarhealth.org", type: "EMAIL" },
      "[ROUTING_1]": { value: "021000021", type: "US_ABA_ROUTING" },
    },
    aiTemplate: `{
  "invoice_number": "INV-2026-0842",
  "vendor_ein": "[EIN_1]",
  "customer_contact": "[PERSON_1]",
  "phone": "[PHONE_1]",
  "email": "[EMAIL_1]",
  "total_usd": "$9,093.00",
  "aba_routing": "[ROUTING_1]"
}`,
  },
  {
    id: "w2",
    label: "Form W-2",
    filename: "w2_wage_statement.pdf",
    originalParts: [
      { text: "FORM W-2 · WAGE AND TAX STATEMENT 2026\n" },
      { text: "EMPLOYER: Pacific Biotech Corp. · EIN " },
      { text: "94-1687665", type: "US_EIN", token: "[EIN_1]" },
      { text: "\nEMPLOYEE: " },
      { text: "David K. Morales", type: "PERSON", token: "[PERSON_1]" },
      { text: " · SSN " },
      { text: "078-05-1120", type: "US_SSN", token: "[SSN_1]" },
      { text: "\nResidence: " },
      {
        text: "1450 Market St, Apt 8B, San Francisco, CA 94103",
        type: "LOCATION",
        token: "[LOC_1]",
      },
      { text: "\nBox 1 Wages: $142,500.00 · Box 2 Fed Tax Withheld: $24,890.00" },
    ],
    redactedText: `FORM W-2 · WAGE AND TAX STATEMENT 2026
EMPLOYER: Pacific Biotech Corp. · EIN [EIN_1]
EMPLOYEE: [PERSON_1] · SSN [SSN_1]
Residence: [LOC_1]
Box 1 Wages: $142,500.00 · Box 2 Fed Tax Withheld: $24,890.00`,
    mapping: {
      "[EIN_1]": { value: "94-1687665", type: "US_EIN" },
      "[PERSON_1]": { value: "David K. Morales", type: "PERSON" },
      "[SSN_1]": { value: "078-05-1120", type: "US_SSN" },
      "[LOC_1]": {
        value: "1450 Market St, Apt 8B, San Francisco, CA 94103",
        type: "LOCATION",
      },
    },
    aiTemplate: `{
  "tax_year": "2026",
  "employer_ein": "[EIN_1]",
  "employee_name": "[PERSON_1]",
  "employee_ssn": "[SSN_1]",
  "address": "[LOC_1]",
  "box_1_wages": "$142,500.00",
  "box_2_federal_withheld": "$24,890.00"
}`,
  },
];

export function LiveDemo() {
  const { locale } = useLocale();
  const isEn = locale === "en";
  const examples = isEn ? EXAMPLES_EN : EXAMPLES_ES;

  const [selectedIdx, setSelectedIdx] = useState(0);
  const [aiView, setAiView] = useState<"bars" | "tokens">("bars");
  const [decrypted, setDecrypted] = useState(false);
  const [showTable, setShowTable] = useState(false);

  const safeIdx = selectedIdx < examples.length ? selectedIdx : 0;
  const doc = examples[safeIdx];

  const flatMapping = useMemo(
    () =>
      Object.fromEntries(
        Object.entries(doc.mapping).map(([token, info]) => [token, info.value]),
      ),
    [doc],
  );

  const tokenTypes = useMemo(
    () =>
      Object.fromEntries(
        Object.entries(doc.mapping).map(([token, info]) => [token, info.type]),
      ),
    [doc],
  );

  return (
    <div id="demo" className="scroll-mt-20">
      {/* Selector de ejemplo ficticio */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {isEn ? "Sample document:" : "Ejemplo ficticio:"}
          </span>
          {examples.map((item, idx) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setSelectedIdx(idx);
                setDecrypted(false);
              }}
              className={`rounded-xl border px-3.5 py-1.5 text-xs font-semibold transition ${
                safeIdx === idx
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
          {showTable
            ? isEn
              ? "Hide lookup table"
              : "Ocultar tabla de equivalencias"
            : isEn
              ? "View lookup table (mapping)"
              : "Ver tabla de equivalencias (mapping)"}
        </button>
      </div>

      {/* 3 columnas: Tu documento | Lo que ve la IA | Tu resultado */}
      <div className="grid gap-4 lg:grid-cols-3">
        {/* Columna 1: Tu documento */}
        <div className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-rose-300">
                {isEn ? "1 · Your document" : "1 · Tu documento"}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">{doc.filename}</p>
            </div>
            <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-rose-300">
              {isEn ? "Contains raw PII" : "Con PII real"}
            </span>
          </div>

          <div className="mt-4 flex-1 whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-[12px] leading-relaxed text-slate-200">
            {doc.originalParts.map((part, idx) => {
              if (!part.type) return <span key={idx}>{part.text}</span>;
              const color = ENTITY_COLORS[part.type] ?? "#fb7185";
              return (
                <span
                  key={idx}
                  title={
                    isEn ? `Masked as ${part.token}` : `Se ocultará como ${part.token}`
                  }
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
            {isEn
              ? `We extract text from your PDF or scan and detect ${Object.keys(doc.mapping).length} sensitive entities.`
              : `Extraemos el texto del PDF o imagen y detectamos ${Object.keys(doc.mapping).length} datos sensibles.`}
          </p>
        </div>

        {/* Columna 2: Lo que ve la IA */}
        <div className="flex flex-col rounded-2xl border border-sky-500/30 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-sky-300">
                {isEn ? "2 · What AI sees" : "2 · Lo que ve la IA"}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                Claude · GPT · Gemini · Bedrock
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setAiView((v) => (v === "bars" ? "tokens" : "bars"))}
                className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-0.5 text-[10px] font-semibold text-slate-300 transition hover:border-sky-500/50 hover:text-sky-200"
              >
                {aiView === "bars"
                  ? isEn
                    ? "🏷️ Show tags"
                    : "🏷️ Ver etiquetas"
                  : isEn
                    ? "⬛ Black bars"
                    : "⬛ Ver tachado"}
              </button>
              <span className="rounded-full bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-sky-300">
                {isEn ? "0 real PII sent" : "0 datos reales"}
              </span>
            </div>
          </div>

          <div className="mt-4 flex-1 rounded-xl border border-slate-800 bg-slate-900/90 p-4">
            <RedactedDocument
              key={`${locale}-${doc.id}-${aiView}`}
              redactedText={doc.redactedText}
              mapping={flatMapping}
              tokenTypes={tokenTypes}
              mode={aiView}
              locale={locale}
              className="text-[12px] leading-[1.75] text-slate-300"
            />
          </div>
          <p className="mt-3 text-[11px] text-slate-500">
            {isEn
              ? "Send only this masked text to your LLM. Your LLM API key never touches our servers."
              : "Envías solo este texto a tu modelo habitual. Tu API key de IA nunca pasa por nosotros."}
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
                {isEn ? "3 · Your result" : "3 · Tu resultado"}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                {decrypted
                  ? isEn
                    ? "Real values restored locally"
                    : "Datos restaurados en local"
                  : isEn
                    ? "AI response with placeholders"
                    : "Respuesta de la IA con etiquetas"}
              </p>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                decrypted
                  ? "bg-emerald-500/20 text-emerald-300"
                  : "bg-slate-800 text-slate-300"
              }`}
            >
              {decrypted
                ? isEn
                  ? "🔓 Decrypted"
                  : "🔓 Desencriptado"
                : isEn
                  ? "🔒 Masked"
                  : "🔒 Protegido"}
            </span>
          </div>

          <div className="mt-4 flex-1 overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/90 p-4">
            <RedactedDocument
              key={`${locale}-${doc.id}-res`}
              redactedText={doc.aiTemplate}
              mapping={flatMapping}
              tokenTypes={tokenTypes}
              mode={decrypted ? "revealed" : "bars"}
              locale={locale}
              onTokenClick={() => setDecrypted((v) => !v)}
              className="text-[12px] leading-[1.75] text-emerald-200"
            />
          </div>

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
              ? isEn
                ? "🔒 View masked placeholders again"
                : "🔒 Volver a ver con etiquetas"
              : isEn
                ? "🔑 Apply decryption key"
                : "🔑 Aplicar clave de desencriptación"}
          </button>
        </div>
      </div>

      {/* Tabla de equivalencias opcional */}
      {showTable && (
        <div className="mt-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            {isEn ? (
              <>
                Lookup table (<code className="text-emerald-300">mapping</code>) — stays on your
                side and never reaches the LLM
              </>
            ) : (
              <>
                Tabla de equivalencias (<code className="text-emerald-300">mapping</code>) — se
                queda en tu lado y nunca viaja al LLM
              </>
            )}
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
