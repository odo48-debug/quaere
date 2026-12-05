"use client";

import Link from "next/link";
import { useLocale } from "@/lib/i18n";

export function SiteFooter() {
  const { locale } = useLocale();
  const isEn = locale === "en";

  return (
    <footer className="border-t border-slate-800/80 bg-slate-950">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 py-10 sm:flex-row sm:px-6">
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <span className="text-base">🛡️</span>
          <span>
            <strong className="font-semibold text-white">
              Quaere<span className="text-emerald-400">.</span>
            </strong>{" "}
            —{" "}
            {isEn
              ? "reversible PII tokenization for enterprise LLMs"
              : "tokenización reversible de PII para LLMs"}
          </span>
        </div>
        <div className="flex items-center gap-5 text-sm text-slate-400">
          <Link href="/extract" className="transition hover:text-white">
            {isEn ? "Console" : "Consola"}
          </Link>
          <Link href="/dashboard" className="transition hover:text-white">
            {isEn ? "Audit" : "Auditoría"}
          </Link>
          <Link href="/docs" className="transition hover:text-white">
            API Docs
          </Link>
        </div>
      </div>
      <p className="pb-8 text-center text-xs text-slate-600">
        {isEn
          ? "SSN · EIN · ITIN · ABA Routing · IBAN · DNI checksum-verified — Stateless Zero-Data Retention (HIPAA, SOC 2 & GDPR ready)"
          : "DNI · NIE · CIF · IBAN · CCC · SSN · EIN con validación oficial — Zero-Data Retention (RGPD, HIPAA y SOC 2)"}
      </p>
    </footer>
  );
}
