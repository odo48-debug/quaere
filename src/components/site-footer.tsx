import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="border-t border-slate-800/80 bg-slate-950">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 py-10 sm:flex-row sm:px-6">
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <span className="text-base">🛡️</span>
          <span>
            Privacy<span className="text-emerald-400">Proxy</span> — tokenización
            reversible de PII para LLMs
          </span>
        </div>
        <div className="flex items-center gap-5 text-sm text-slate-400">
          <Link href="/extract" className="transition hover:text-white">
            Consola
          </Link>
          <Link href="/dashboard" className="transition hover:text-white">
            Auditoría
          </Link>
          <Link href="/docs" className="transition hover:text-white">
            API Docs
          </Link>
        </div>
      </div>
      <p className="pb-8 text-center text-xs text-slate-600">
        DNI · NIE · CIF · IBAN · CCC con validación de dígito de control — Vault AES-256-GCM con
        TTL (Zero-Data Retention)
      </p>
    </footer>
  );
}