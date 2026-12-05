"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ENTITY_COLORS,
  getEntityLabel,
  type BackendHealth,
  type RedactDocumentResponse,
} from "@/lib/entities";
import {
  RedactedDocument,
  type RedactionViewMode,
} from "@/components/redacted-document";
import { useLocale } from "@/lib/i18n";

function isSupportedDocument(file: File): boolean {
  const lower = file.name.toLowerCase();
  return (
    file.type === "application/pdf" ||
    file.type.startsWith("image/") ||
    /\.(pdf|png|jpe?g|webp|tiff?|bmp)$/i.test(lower)
  );
}

export default function DocumentConsolePage() {
  const { locale } = useLocale();
  const isEn = locale === "en";

  const [health, setHealth] = useState<BackendHealth | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [imagePreviewUrl, setImagePreviewUrl] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RedactDocumentResponse | null>(null);
  const [viewMode, setViewMode] = useState<RedactionViewMode>("bars");
  const [revealMapping, setRevealMapping] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function loadHealth() {
      try {
        const res = await fetch("/api/proxy/health", { cache: "no-store" });
        const data = await res.json();
        if (!active) return;
        if (!res.ok) {
          setHealth(null);
          setHealthError(data?.detail ?? `HTTP ${res.status}`);
          return;
        }
        setHealth(data as BackendHealth);
        setHealthError(null);
      } catch {
        if (!active) return;
        setHealth(null);
        setHealthError(
          isEn ? "Could not connect to Quaere API." : "No se pudo conectar con la API de Quaere.",
        );
      }
    }
    void loadHealth();
    return () => {
      active = false;
    };
  }, [isEn]);

  useEffect(() => {
    return () => {
      if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl);
    };
  }, [imagePreviewUrl]);

  function handleSelectFile(next: File) {
    setError(null);
    if (!isSupportedDocument(next)) {
      setError(
        isEn
          ? "Unsupported format. Upload a PDF or image (PNG, JPG, WEBP, TIFF, BMP)."
          : "Formato no soportado. Sube un PDF o una imagen (PNG, JPG, WEBP, TIFF, BMP).",
      );
      return;
    }
    if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl);
    const isImage =
      next.type.startsWith("image/") || /\.(png|jpe?g|webp|tiff?|bmp)$/i.test(next.name);
    setImagePreviewUrl(isImage ? URL.createObjectURL(next) : null);
    setFile(next);
    setResult(null);
    setRevealMapping(false);
  }

  async function handleRedact() {
    if (!file || busy) return;
    setBusy(true);
    setError(null);
    setResult(null);

    try {
      const form = new FormData();
      form.append("file", file, file.name);
      form.append("language", locale);

      const res = await fetch("/api/proxy/redact", {
        method: "POST",
        body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail ?? `Error ${res.status}`);
      setResult(data as RedactDocumentResponse);
      setViewMode("bars");
    } catch (err) {
      setError(err instanceof Error ? err.message : isEn ? "Unknown error" : "Error desconocido");
    } finally {
      setBusy(false);
    }
  }

  async function copyText(key: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(key);
      setTimeout(() => setCopied(null), 1600);
    } catch {
      setError(isEn ? "Could not copy to clipboard." : "No se pudo copiar al portapapeles.");
    }
  }

  function downloadMapping() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result.mapping, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${result.audit_id}_mapping.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const mappingEntries = useMemo(
    () => (result ? Object.entries(result.mapping) : []),
    [result],
  );

  return (
    <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
      {/* Cabecera */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-emerald-400">
            {isEn ? "POST /v1/redact · Zero LLM keys required" : "POST /v1/redact · Sin claves de LLM"}
          </p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-white sm:text-4xl">
            {isEn
              ? "Extract text and mask sensitive PII from your document"
              : "Extrae texto y oculta los datos sensibles de tu documento"}
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-slate-400">
            {isEn ? (
              <>
                Upload a digital or scanned PDF or image. You get clean placeholder-masked text ready
                for any LLM plus your local lookup table (
                <code className="text-slate-300">mapping</code>) to restore real values on your side.
              </>
            ) : (
              <>
                Sube un PDF (digital o escaneado) o una imagen. Obtendrás el texto limpio con
                etiquetas para enviarlo al LLM que quieras y tu tabla de equivalencias (
                <code className="text-slate-300">mapping</code>) para restaurar los datos en tu lado.
              </>
            )}
          </p>
        </div>

        <div>
          {health ? (
            <span className="inline-flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 font-mono text-xs text-emerald-200">
              <span className="size-2 rounded-full bg-emerald-400" />
              {isEn ? "Engine" : "Motor"} {health.nlp.engine} · OCR {health.ocr?.engine ?? "off"}
            </span>
          ) : (
            <span className="inline-flex rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-300">
              {healthError ?? (isEn ? "Connecting…" : "Conectando…")}
            </span>
          )}
        </div>
      </div>

      {/* Zona de subida */}
      <div className="mt-7 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div
          role="button"
          tabIndex={0}
          onClick={() => fileRef.current?.click()}
          onKeyDown={(e) => e.key === "Enter" && fileRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const dropped = e.dataTransfer.files[0];
            if (dropped) handleSelectFile(dropped);
          }}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition ${
            dragging
              ? "border-emerald-400 bg-emerald-500/10"
              : file
                ? "border-emerald-500/40 bg-emerald-500/5"
                : "border-slate-700 hover:border-slate-500"
          }`}
        >
          <input
            ref={fileRef}
            type="file"
            accept="application/pdf,image/png,image/jpeg,image/webp,image/tiff,image/bmp"
            className="hidden"
            onChange={(e) => {
              const chosen = e.target.files?.[0];
              if (chosen) handleSelectFile(chosen);
              e.target.value = "";
            }}
          />
          <p className="text-3xl">{imagePreviewUrl ? "🖼️" : file ? "✅" : "📄"}</p>
          <p className="mt-2 text-sm font-semibold text-slate-100">
            {file
              ? file.name
              : isEn
                ? "Drop a PDF or image (PNG, JPG, WEBP) or click to browse"
                : "Arrastra un PDF o imagen (PNG, JPG, WEBP) o haz clic aquí"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {file
              ? isEn
                ? `${(file.size / 1024).toFixed(1)} KB · ready to extract text and mask PII (${locale.toUpperCase()})`
                : `${(file.size / 1024).toFixed(1)} KB · listo para extraer texto y ocultar PII (${locale.toUpperCase()})`
              : isEn
                ? "W-9s, W-2s, 1099s, ACH invoices, contracts, medical intake forms, or ID scans."
                : "Notas simples, facturas, nóminas, contratos o fotos de documentos de identidad."}
          </p>
        </div>

        {imagePreviewUrl && (
          <div className="mt-4 overflow-hidden rounded-xl border border-slate-800 bg-slate-950 p-2">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={imagePreviewUrl}
              alt={file?.name ?? (isEn ? "Document" : "Documento")}
              className="mx-auto max-h-48 rounded-lg object-contain"
            />
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-500">
            {isEn ? (
              <>
                In production, deploy Quaere (<code className="text-slate-300">privacy-proxy/</code>)
                inside your own VPC so files never leave your private network.
              </>
            ) : (
              <>
                En producción despliega Quaere (<code className="text-slate-300">privacy-proxy/</code>)
                en tu propia infraestructura para que el archivo nunca salga de tu red.
              </>
            )}
          </p>
          <button
            type="button"
            onClick={() => void handleRedact()}
            disabled={!file || busy}
            className="rounded-xl bg-emerald-500 px-6 py-2.5 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/20 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy
              ? isEn
                ? "Extracting & masking PII…"
                : "Extrayendo y ocultando PII…"
              : isEn
                ? "🛡️ Extract & mask sensitive PII"
                : "🛡️ Extraer y ocultar datos sensibles"}
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
          ⚠️ {error}
        </div>
      )}

      {/* Resultados: Texto para tu IA + Tabla de equivalencias */}
      {result && (
        <div className="mt-6 grid gap-6 lg:grid-cols-12">
          {/* Izquierda: Texto anonimizado listo para enviar al LLM */}
          <div className="rounded-2xl border border-sky-500/30 bg-slate-900/60 p-5 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-semibold text-white">
                  {isEn ? "1 · What you send to your AI" : "1 · Lo que envías a tu IA"}
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  {result.source_type.toUpperCase()} ({result.ocr_engine}) · {result.pages.length}{" "}
                  {isEn
                    ? result.pages.length === 1
                      ? "page"
                      : "pages"
                    : result.pages.length === 1
                      ? "página"
                      : "páginas"}{" "}
                  · {result.usage.entities_redacted}{" "}
                  {isEn ? "entities masked" : "datos ocultados"} ·{" "}
                  {result.usage.processing_time_ms} ms
                </p>
              </div>
              <button
                type="button"
                onClick={() => void copyText("redacted", result.redacted_text)}
                className="rounded-lg bg-sky-500/20 px-3 py-1.5 text-xs font-semibold text-sky-200 transition hover:bg-sky-500/30"
              >
                {copied === "redacted"
                  ? isEn
                    ? "✓ Copied"
                    : "✓ Copiado"
                  : isEn
                    ? "Copy masked text for AI"
                    : "Copiar texto para tu IA"}
              </button>
            </div>

            {/* Selector de vista: Tachado animado | Etiquetas IA | Desencriptado */}
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2">
              <div
                role="group"
                aria-label={isEn ? "Document view mode" : "Modo de visualización"}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 p-0.5 text-[11px] font-semibold"
              >
                <button
                  type="button"
                  onClick={() => setViewMode("bars")}
                  className={`rounded-md px-2.5 py-1 transition ${
                    viewMode === "bars"
                      ? "bg-slate-800 text-white shadow-sm ring-1 ring-slate-700"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {isEn ? "⬛ Redacted" : "⬛ Tachado"}
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("tokens")}
                  className={`rounded-md px-2.5 py-1 transition ${
                    viewMode === "tokens"
                      ? "bg-sky-500/20 text-sky-300 ring-1 ring-sky-500/40"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {isEn ? "🏷️ AI Tags" : "🏷️ Etiquetas IA"}
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("revealed")}
                  className={`rounded-md px-2.5 py-1 transition ${
                    viewMode === "revealed"
                      ? "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/40"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {isEn ? "🔓 Original" : "🔓 Original"}
                </button>
              </div>

              <button
                type="button"
                onClick={() =>
                  setViewMode((prev) => (prev === "revealed" ? "bars" : "revealed"))
                }
                className={`rounded-lg px-3 py-1 text-[11px] font-bold transition ${
                  viewMode === "revealed"
                    ? "border border-slate-700 bg-slate-900 text-slate-200 hover:border-slate-500"
                    : "bg-emerald-500 text-slate-950 shadow-sm shadow-emerald-500/20 hover:bg-emerald-400"
                }`}
              >
                {viewMode === "revealed"
                  ? isEn
                    ? "⬛ Re-redact document"
                    : "⬛ Volver a tachar"
                  : isEn
                    ? "🔑 Reveal with local key"
                    : "🔑 Desencriptar en local"}
              </button>
            </div>

            <div className="mt-3 max-h-[480px] overflow-auto rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-inner">
              <div className="mb-3 flex items-center justify-between border-b border-slate-800/90 pb-2 text-[10px] font-semibold uppercase tracking-widest">
                <span className="truncate text-slate-500">{file?.name ?? "document"}</span>
                <span
                  className={`rounded px-2 py-0.5 ${
                    viewMode === "revealed"
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-slate-950 text-amber-300 ring-1 ring-slate-700"
                  }`}
                >
                  {viewMode === "revealed"
                    ? isEn
                      ? "DECRYPTED · LOCAL ONLY"
                      : "DESENCRIPTADO · SOLO LOCAL"
                    : isEn
                      ? "REDACTED · ZERO PII SENT"
                      : "TACHADO · 0 PII EXPUESTA"}
                </span>
              </div>
              <RedactedDocument
                key={result.audit_id}
                redactedText={result.redacted_text}
                mapping={result.mapping}
                entitiesFound={result.entities_found}
                mode={viewMode}
                locale={locale}
                onTokenClick={() =>
                  setViewMode((prev) => (prev === "revealed" ? "bars" : "revealed"))
                }
              />
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
              <span className="font-mono">
                {isEn ? "Receipt" : "Recibo"}: {result.audit_id}
              </span>
              <span className="font-mono">SHA-256: {result.document_sha256.slice(0, 16)}…</span>
            </div>
          </div>

          {/* Derecha: Tabla de equivalencias (mapping) */}
          <div className="rounded-2xl border border-emerald-500/30 bg-slate-900/60 p-5 lg:col-span-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-semibold text-white">
                  {isEn ? "2 · Your lookup table (mapping)" : "2 · Tu tabla de equivalencias"}
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  {isEn
                    ? "Stays on your side to restore real values in the LLM output."
                    : "Se queda en tu lado para restaurar la respuesta del LLM."}
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setRevealMapping((v) => !v)}
                  className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:border-slate-500 hover:text-white"
                >
                  {revealMapping
                    ? isEn
                      ? "🔒 Hide"
                      : "🔒 Ocultar"
                    : isEn
                      ? "🔓 Reveal values"
                      : "🔓 Mostrar valores"}
                </button>
                <button
                  type="button"
                  onClick={downloadMapping}
                  className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20"
                >
                  JSON
                </button>
              </div>
            </div>

            {mappingEntries.length === 0 ? (
              <p className="mt-4 rounded-xl border border-dashed border-slate-700 p-6 text-center text-xs text-slate-500">
                {isEn
                  ? "No sensitive PII detected in this document."
                  : "No se detectó PII sensible en este documento."}
              </p>
            ) : (
              <div className="mt-4 max-h-[460px] space-y-2 overflow-auto">
                {mappingEntries.map(([token, original]) => {
                  const info = result.entities_found[token];
                  const etype = info?.entity_type ?? "PII";
                  const color = ENTITY_COLORS[etype] ?? "#34d399";
                  return (
                    <div
                      key={token}
                      className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs"
                    >
                      <div className="flex items-center gap-2">
                        <span
                          className="rounded px-1.5 py-0.5 font-mono font-semibold"
                          style={{
                            backgroundColor: `${color}26`,
                            color,
                            border: `1px solid ${color}55`,
                          }}
                        >
                          {token}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {getEntityLabel(etype, locale)}
                        </span>
                      </div>
                      <span className="truncate font-mono text-slate-200">
                        {revealMapping ? original : "•".repeat(Math.min(original.length, 12))}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
