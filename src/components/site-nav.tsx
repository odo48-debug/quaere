"use client";

import Link from "next/link";
import { useLocale } from "@/lib/i18n";

export function SiteNav() {
  const { locale, setLocale } = useLocale();
  const isEn = locale === "en";

  const links = isEn
    ? [
        { href: "/", label: "Home" },
        { href: "/extract", label: "Console" },
        { href: "/dashboard", label: "Audit & Usage" },
        { href: "/docs", label: "API Docs" },
      ]
    : [
        { href: "/", label: "Inicio" },
        { href: "/extract", label: "Consola" },
        { href: "/dashboard", label: "Auditoría y Uso" },
        { href: "/docs", label: "API Docs" },
      ];

  return (
    <header className="sticky top-0 z-50 border-b border-slate-800/80 bg-slate-950/80 backdrop-blur">
      <nav className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-emerald-400 to-teal-600 text-lg shadow-lg shadow-emerald-500/20">
            🛡️
          </span>
          <span className="text-base font-semibold tracking-tight text-white">
            Privacy<span className="text-emerald-400">Proxy</span>
          </span>
        </Link>

        <div className="hidden items-center gap-1 sm:flex">
          {links.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="rounded-lg px-3 py-2 text-sm text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
            >
              {link.label}
            </Link>
          ))}
        </div>

        <div className="flex items-center gap-2.5">
          <div
            role="group"
            aria-label={isEn ? "Language selector" : "Selector de idioma"}
            className="inline-flex items-center rounded-lg border border-slate-800 bg-slate-900/90 p-0.5 text-xs font-semibold"
          >
            <button
              type="button"
              onClick={() => setLocale("es")}
              className={`rounded-md px-2.5 py-1 transition ${
                locale === "es"
                  ? "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/40"
                  : "text-slate-400 hover:text-slate-200"
              }`}
              title="Español (España / UE)"
            >
              ES
            </button>
            <button
              type="button"
              onClick={() => setLocale("en")}
              className={`rounded-md px-2.5 py-1 transition ${
                locale === "en"
                  ? "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/40"
                  : "text-slate-400 hover:text-slate-200"
              }`}
              title="English (United States)"
            >
              EN
            </button>
          </div>

          <Link
            href="/extract"
            className="rounded-lg bg-emerald-500 px-3.5 py-2 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/25 transition hover:bg-emerald-400 sm:px-4"
          >
            {isEn ? "Open Console →" : "Abrir Consola →"}
          </Link>
        </div>
      </nav>
    </header>
  );
}
