"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ENTITY_COLORS,
  type DailyUsageRow,
  type DashboardMetricsResponse,
} from "@/lib/entities";
import { useLocale, type Locale } from "@/lib/i18n";

function fmt(n: number, locale: Locale): string {
  return n.toLocaleString(locale === "en" ? "en-US" : "es-ES");
}

function fmtDate(iso: string, locale: Locale): string {
  const [, month, day] = iso.split("-");
  return locale === "en" ? `${month}/${day}` : `${day}/${month}`;
}

function fmtClock(ts: number, locale: Locale): string {
  return new Date(ts).toLocaleTimeString(locale === "en" ? "en-US" : "es-ES", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function fmtTtl(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const min = Math.floor(total / 60);
  const sec = total % 60;
  return min > 0 ? `${min}m ${sec.toString().padStart(2, "0")}s` : `${sec}s`;
}

function Kpi({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  accent?: string;
}) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-2 text-3xl font-bold tracking-tight" style={{ color: accent ?? "#f1f5f9" }}>
        {value}
      </p>
      <p className="mt-1 text-xs text-slate-500">{sub}</p>
    </div>
  );
}

function CallsChart({ data, locale }: { data: DailyUsageRow[]; locale: Locale }) {
  const isEn = locale === "en";
  if (data.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-700 p-10 text-center text-sm text-slate-500">
        {isEn
          ? "No daily activity recorded yet. Process a document in the Console or via API to see live metrics."
          : "Sin actividad diaria registrada todavía. Envía una petición en la Consola o por API para ver métricas reales."}
      </p>
    );
  }

  const width = 640;
  const height = 220;
  const padL = 44;
  const padB = 26;
  const padT = 12;
  const innerW = width - padL - 12;
  const innerH = height - padT - padB;
  const max = Math.max(...data.map((d) => d.calls), 1);
  const barW = innerW / data.length;

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="w-full"
      role="img"
      aria-label={isEn ? "API calls per day" : "Llamadas por día"}
    >
      {[0, 0.5, 1].map((fraction) => {
        const y = padT + innerH * (1 - fraction);
        return (
          <g key={fraction}>
            <line x1={padL} x2={width - 12} y1={y} y2={y} stroke="#1e293b" strokeDasharray="3 4" />
            <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10" fill="#64748b">
              {Math.round(max * fraction)}
            </text>
          </g>
        );
      })}
      {data.map((day, index) => {
        const h = (day.calls / max) * innerH;
        const barWidth = Math.min(barW * 0.64, 56);
        const x = padL + index * barW + (barW - barWidth) / 2;
        const y = padT + innerH - h;
        const isLatest = index === data.length - 1;
        return (
          <g key={day.date}>
            <rect
              x={x}
              y={y}
              width={barWidth}
              height={Math.max(h, 2)}
              rx={4}
              fill={isLatest ? "#34d399" : "#2dd4bf"}
              opacity={isLatest ? 1 : 0.6}
            >
              <title>
                {isEn
                  ? `${day.date}: ${fmt(day.calls, locale)} calls · ${fmt(day.entities, locale)} entities`
                  : `${day.date}: ${fmt(day.calls, locale)} llamadas · ${fmt(day.entities, locale)} entidades`}
              </title>
            </rect>
            <text
              x={x + barWidth / 2}
              y={height - 8}
              textAnchor="middle"
              fontSize="9.5"
              fill={isLatest ? "#34d399" : "#64748b"}
            >
              {fmtDate(day.date, locale)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function EntitiesDonut({
  byType,
  locale,
}: {
  byType: Record<string, number>;
  locale: Locale;
}) {
  const isEn = locale === "en";
  const entries = Object.entries(byType)
    .filter(([, count]) => count > 0)
    .sort((a, b) => b[1] - a[1]);

  if (entries.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-700 p-10 text-center text-sm text-slate-500">
        {isEn ? "No masked entities recorded yet." : "Sin entidades anonimizadas todavía."}
      </p>
    );
  }

  const total = entries.reduce((acc, [, count]) => acc + count, 0) || 1;
  const r = 64;
  const circumference = 2 * Math.PI * r;
  const segments = entries.reduce<
    Array<{ type: string; count: number; share: number; dash: number; offset: number }>
  >((acc, [type, count]) => {
    const prevOffset = acc.length > 0 ? acc[acc.length - 1].offset + acc[acc.length - 1].dash : 0;
    const share = count / total;
    const dash = share * circumference;
    acc.push({ type, count, share, dash, offset: prevOffset });
    return acc;
  }, []);

  return (
    <div className="flex flex-wrap items-center gap-6">
      <svg
        viewBox="0 0 180 180"
        className="size-44 shrink-0 -rotate-90"
        role="img"
        aria-label={isEn ? "Entities by type" : "Entidades por tipo"}
      >
        <circle cx="90" cy="90" r={r} fill="none" stroke="#1e293b" strokeWidth="24" />
        {segments.map(({ type, count, share, dash, offset }) => (
          <circle
            key={type}
            cx="90"
            cy="90"
            r={r}
            fill="none"
            stroke={ENTITY_COLORS[type] ?? "#94a3b8"}
            strokeWidth="24"
            strokeDasharray={`${Math.max(dash - 2, 0)} ${circumference - dash + 2}`}
            strokeDashoffset={-offset}
          >
            <title>{`${type}: ${fmt(count, locale)} (${(share * 100).toFixed(1)}%)`}</title>
          </circle>
        ))}
      </svg>
      <div className="min-w-48 flex-1">
        <p className="text-2xl font-bold text-white">{fmt(total, locale)}</p>
        <p className="mb-3 text-xs text-slate-500">
          {isEn ? "unique tokens masked" : "tokens únicos anonimizados"}
        </p>
        <ul className="space-y-1.5">
          {entries.slice(0, 8).map(([type, count]) => (
            <li key={type} className="flex items-center gap-2 text-sm">
              <span
                className="size-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: ENTITY_COLORS[type] ?? "#94a3b8" }}
              />
              <span className="font-mono text-xs text-slate-300">{type}</span>
              <span className="ml-auto text-slate-400">{fmt(count, locale)}</span>
              <span className="w-12 text-right text-xs text-slate-600">
                {((count / total) * 100).toFixed(1)}%
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const { locale } = useLocale();
  const isEn = locale === "en";

  const [data, setData] = useState<DashboardMetricsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [burning, setBurning] = useState<string | null>(null);

  const fetchMetrics = useCallback(async (): Promise<DashboardMetricsResponse> => {
    const res = await fetch("/api/proxy/metrics", { cache: "no-store" });
    const body = await res.json();
    if (!res.ok) throw new Error(body?.detail ?? `HTTP ${res.status}`);
    return body as DashboardMetricsResponse;
  }, []);

  const load = useCallback(async () => {
    try {
      const next = await fetchMetrics();
      setData(next);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : isEn ? "Network error" : "Error de red");
    }
  }, [fetchMetrics, isEn]);

  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const next = await fetchMetrics();
        if (!active) return;
        setData(next);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : isEn ? "Network error" : "Error de red");
      }
    }
    void refresh();
    const poll = setInterval(() => void refresh(), 5000);
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      active = false;
      clearInterval(poll);
      clearInterval(tick);
    };
  }, [fetchMetrics, isEn]);

  const burn = useCallback(
    async (sessionId: string) => {
      setBurning(sessionId);
      try {
        const res = await fetch(`/api/proxy/sessions/${encodeURIComponent(sessionId)}`, {
          method: "DELETE",
        });
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          setError(
            body?.detail ??
              (isEn
                ? `Could not burn session (${res.status}).`
                : `No se pudo quemar la sesión (${res.status}).`),
          );
        }
        await load();
      } finally {
        setBurning(null);
      }
    },
    [load, isEn],
  );

  const todayStr = new Date().toISOString().slice(0, 10);
  const today = useMemo(
    () => data?.daily.find((d) => d.date === todayStr),
    [data, todayStr],
  );

  if (!data && !error) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-24 text-center text-slate-400 sm:px-6">
        {isEn ? "Connecting to Quaere API…" : "Conectando con la API de Quaere…"}
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-24 text-center sm:px-6">
        <p className="text-rose-300">
          {isEn
            ? `Could not load live metrics: ${error}`
            : `No se pudieron cargar las métricas reales: ${error}`}
        </p>
        <p className="mt-2 text-xs text-slate-500">
          {isEn ? (
            <>
              Verify that the Python backend is running in{" "}
              <code className="text-slate-300">privacy-proxy/</code> (port 8000) and that{" "}
              <code className="text-slate-300">PRIVACY_PROXY_API_KEY</code> is valid.
            </>
          ) : (
            <>
              Comprueba que el backend Python esté ejecutándose en{" "}
              <code className="text-slate-300">privacy-proxy/</code> (puerto 8000) y que la API key
              configurada en <code className="text-slate-300">PRIVACY_PROXY_API_KEY</code> sea
              válida.
            </>
          )}
        </p>
        <button
          onClick={() => void load()}
          className="mt-5 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950"
        >
          {isEn ? "Retry" : "Reintentar"}
        </button>
      </div>
    );
  }

  const calls = data.usage.calls ?? 0;
  const redactions = data.usage.redactions ?? 0;
  const rehydrations = data.usage.rehydrations ?? 0;
  const entities = data.usage.entities_redacted ?? 0;
  const characters = data.usage.characters_processed ?? 0;
  const pages = data.usage.pages_processed ?? 0;
  const totalMs = data.usage.processing_time_ms ?? 0;
  const ttlMs = (data.limits.vault_ttl_seconds || 900) * 1000;

  const avgEntitiesPerCall = redactions > 0 ? (entities / redactions).toFixed(1) : "0";
  const avgMsPerCall = calls > 0 ? Math.round(totalMs / calls) : 0;

  return (
    <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-semibold uppercase tracking-wide text-emerald-400">
            {isEn ? "Live telemetry" : "Telemetría real"}
          </p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-4xl">
            {isEn ? "API usage & vault status" : "Uso de la API y estado del vault"}
          </h1>
          <p className="mt-2 max-w-2xl text-slate-400">
            {isEn ? (
              <>
                Live metrics read directly from{" "}
                <code className="text-slate-300">GET /v1/usage/me</code> and{" "}
                <code className="text-slate-300">GET /health</code> with zero mocked data.
              </>
            ) : (
              <>
                Datos en vivo leídos directamente de{" "}
                <code className="text-slate-300">GET /v1/usage/me</code> y{" "}
                <code className="text-slate-300">GET /health</code> sin métricas simuladas.
              </>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {data.health && (
            <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono text-xs text-slate-300">
              {data.health.nlp.engine} · {data.health.redis.backend} · {data.health.vault.cipher}
            </span>
          )}
          <span className="flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300">
            <span className="size-1.5 animate-pulse rounded-full bg-emerald-400" />
            {isEn ? "live" : "en vivo"} · {fmtClock(data.generatedAt, locale)}
          </span>
          <Link
            href="/extract"
            className="rounded-xl bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/20 transition hover:bg-emerald-400"
          >
            {isEn ? "Process document →" : "Procesar documento →"}
          </Link>
        </div>
      </div>

      {/* KPIs */}
      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi
          label={isEn ? "Total API calls" : "Llamadas reales"}
          value={fmt(calls, locale)}
          sub={
            isEn
              ? `Today: ${fmt(today?.calls ?? 0, locale)} · ${fmt(redactions, locale)} redactions · ${fmt(rehydrations, locale)} rehydrations`
              : `Hoy: ${fmt(today?.calls ?? 0, locale)} · ${fmt(redactions, locale)} redacciones · ${fmt(rehydrations, locale)} rehidrataciones`
          }
          accent="#34d399"
        />
        <Kpi
          label={isEn ? "Entities masked" : "Entidades anonimizadas"}
          value={fmt(entities, locale)}
          sub={
            isEn
              ? `${avgEntitiesPerCall} avg tokens per redaction`
              : `${avgEntitiesPerCall} tokens por redacción de media`
          }
          accent="#38bdf8"
        />
        <Kpi
          label={isEn ? "Characters processed" : "Caracteres procesados"}
          value={fmt(characters, locale)}
          sub={
            isEn
              ? `${fmt(pages, locale)} pages · ${avgMsPerCall} ms/call avg`
              : `${fmt(pages, locale)} páginas PDF · ${avgMsPerCall} ms/llamada de media`
          }
          accent="#a78bfa"
        />
        <Kpi
          label={isEn ? "Active vault sessions" : "Sesiones activas en vault"}
          value={String(data.active_sessions.length)}
          sub={`${data.health?.vault.cipher ?? "AES-256-GCM"} · TTL ${data.limits.vault_ttl_seconds}s`}
          accent="#fb923c"
        />
      </div>

      {/* Gráficos */}
      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-3">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-semibold text-white">
              {isEn ? "Calls per day (UTC)" : "Llamadas por día (UTC)"}
            </h2>
            <span className="text-xs text-slate-500">
              {isEn ? "last 14 active days" : "últimos 14 días con actividad"}
            </span>
          </div>
          <CallsChart data={data.daily} locale={locale} />
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
          <h2 className="mb-4 font-semibold text-white">
            {isEn ? "Entities by type" : "Entidades por tipo"}
          </h2>
          <EntitiesDonut byType={data.by_type} locale={locale} />
        </div>
      </div>

      {/* Registro de Auditoría verificable sin PII */}
      <div className="mt-6 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-semibold text-white">
              {isEn ? "Zero-PII Audit Log" : "Registro de Auditoría (Zero-PII Audit Log)"}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {isEn
                ? "Cryptographic per-document evidence for HIPAA, SOC 2 & GDPR compliance — never stores raw PII."
                : "Evidencia criptográfica por documento para cumplimiento RGPD / HIPAA / SOC 2 — jamás contiene valores originales."}
            </p>
          </div>
          <span className="font-mono text-xs text-emerald-400">GET /v1/audit</span>
        </div>

        {!data.recent_audits || data.recent_audits.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-700 p-6 text-center text-sm text-slate-500">
            {isEn ? "No audit receipts recorded yet. " : "Aún no hay recibos de auditoría registrados. "}
            <Link href="/extract" className="text-emerald-400 hover:underline">
              {isEn
                ? "Process a PDF or image in the Console"
                : "Procesa un PDF o imagen en la Consola"}
            </Link>{" "}
            {isEn ? "to generate the first receipt." : "para generar el primero."}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="py-2 pr-3">{isEn ? "Receipt" : "Recibo"}</th>
                  <th className="py-2 pr-3">{isEn ? "Time" : "Hora"}</th>
                  <th className="py-2 pr-3">Doc / SHA-256</th>
                  <th className="py-2 pr-3">{isEn ? "Mode" : "Plantilla"}</th>
                  <th className="py-2 pr-3">{isEn ? "PII protected" : "PII protegida"}</th>
                  <th className="py-2 pr-3">{isEn ? "Target LLM" : "LLM destino"}</th>
                  <th className="py-2 pr-3">{isEn ? "Latency" : "Latencia"}</th>
                  <th className="py-2 text-right">Vault</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {data.recent_audits.map((audit) => (
                  <tr key={audit.audit_id}>
                    <td className="py-2.5 pr-3 font-mono text-emerald-300">{audit.audit_id}</td>
                    <td className="py-2.5 pr-3 text-slate-400">
                      {new Date(audit.timestamp).toLocaleTimeString(
                        isEn ? "en-US" : "es-ES",
                        {
                          hour: "2-digit",
                          minute: "2-digit",
                          second: "2-digit",
                        },
                      )}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-slate-300">
                      <span className="uppercase text-slate-400">{audit.source_type}</span> ·{" "}
                      {audit.document_sha256.slice(0, 12)}…
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-slate-300">{audit.template}</td>
                    <td className="py-2.5 pr-3 text-slate-200">
                      {isEn
                        ? `${audit.entities_total} entities (${audit.tokens_rehydrated} rehydrated)`
                        : `${audit.entities_total} entidades (${audit.tokens_rehydrated} rehidratadas)`}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-sky-300">
                      {audit.llm_provider}/{audit.llm_model}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-slate-400">
                      {audit.timings_ms.total_ms} ms
                    </td>
                    <td className="py-2.5 text-right">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          audit.vault_status === "burned"
                            ? "bg-rose-500/15 text-rose-300"
                            : "bg-emerald-500/15 text-emerald-300"
                        }`}
                      >
                        {audit.vault_status === "burned" ? "🔥 burned" : "active"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Sesiones activas */}
      <div className="mt-6 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-semibold text-white">
            {isEn ? "Active sessions in Redis Vault" : "Sesiones activas en Redis Vault"}
          </h2>
          <span className="text-xs text-slate-500">
            {isEn
              ? "Zero-Data Retention · stateless by default on /v1/redact"
              : "Zero-Data Retention · por defecto se queman al instante tras extraer"}
          </span>
        </div>
        {data.active_sessions.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-700 p-6 text-center text-sm text-slate-500">
            {isEn
              ? "0 sessions retained in memory: all keys destroyed after processing."
              : "0 sesiones retenidas en memoria: todas las claves se han destruido tras rehidratar."}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="py-2 pr-4">{isEn ? "Session" : "Sesión"}</th>
                  <th className="py-2 pr-4">{isEn ? "Origin" : "Origen"}</th>
                  <th className="py-2 pr-4">Tokens</th>
                  <th className="py-2 pr-4">{isEn ? "Created" : "Creada"}</th>
                  <th className="py-2 pr-4">{isEn ? "Remaining TTL" : "TTL restante"}</th>
                  <th className="py-2 text-right">{isEn ? "Action" : "Acción"}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {data.active_sessions.map((session) => {
                  const remaining = session.expiresAt - now;
                  const progress = Math.max(0, Math.min(1, remaining / ttlMs));
                  return (
                    <tr key={session.id}>
                      <td className="py-3 pr-4 font-mono text-xs text-emerald-300">
                        {session.id.slice(0, 22)}…
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs text-slate-400">
                        {session.endpoint || "—"}
                      </td>
                      <td className="py-3 pr-4 text-slate-300">{session.tokens}</td>
                      <td className="py-3 pr-4 text-slate-400">
                        {fmtClock(session.createdAt, locale)}
                      </td>
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-800">
                            <div
                              className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-teal-300 transition-all duration-1000"
                              style={{ width: `${progress * 100}%` }}
                            />
                          </div>
                          <span className="text-xs tabular-nums text-slate-400">
                            {fmtTtl(remaining)}
                          </span>
                        </div>
                      </td>
                      <td className="py-3 text-right">
                        <button
                          onClick={() => void burn(session.id)}
                          disabled={burning === session.id}
                          className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs font-semibold text-rose-300 transition hover:bg-rose-500/20 disabled:opacity-50"
                        >
                          {burning === session.id
                            ? isEn
                              ? "Burning…"
                              : "Quemando…"
                            : isEn
                              ? "🔥 Burn"
                              : "🔥 Quemar"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* API Key real conectada */}
      <div className="mt-6 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold text-white">
            {isEn ? "Active API key & environment limits" : "API Key activa y límites del entorno"}
          </h2>
          <span className="text-xs text-slate-500">
            Meter event: <code className="text-slate-300">{data.billing.meter_event_name}</code>
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="py-2 pr-4">{isEn ? "SHA-256 fingerprint" : "Huella SHA-256"}</th>
                <th className="py-2 pr-4">{isEn ? "Environment" : "Entorno"}</th>
                <th className="py-2 pr-4">{isEn ? "Calls" : "Llamadas"}</th>
                <th className="py-2 pr-4">{isEn ? "Entities" : "Entidades"}</th>
                <th className="py-2 pr-4">Rate limit</th>
                <th className="py-2">{isEn ? "Input limits" : "Límites entrada"}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              <tr>
                <td className="py-3 pr-4 font-mono text-xs text-emerald-300">{data.api_key_id}</td>
                <td className="py-3 pr-4 font-mono text-xs text-slate-300">
                  {data.health?.environment ?? "—"}
                </td>
                <td className="py-3 pr-4 tabular-nums text-slate-300">{fmt(calls, locale)}</td>
                <td className="py-3 pr-4 tabular-nums text-slate-300">{fmt(entities, locale)}</td>
                <td className="py-3 pr-4 tabular-nums text-slate-300">
                  {data.limits.rate_limit_per_minute} req/min
                </td>
                <td className="py-3 text-xs text-slate-400">
                  {fmt(data.limits.max_text_chars, locale)} chars · {data.limits.max_pdf_mb} MB PDF
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
