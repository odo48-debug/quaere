import Link from "next/link";

const links = [
  { href: "/", label: "Inicio" },
  { href: "/extract", label: "Consola" },
  { href: "/dashboard", label: "Auditoría y Uso" },
  { href: "/docs", label: "API Docs" },
];

export function SiteNav() {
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

        <Link
          href="/extract"
          className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/25 transition hover:bg-emerald-400"
        >
          Abrir Consola →
        </Link>
      </nav>
    </header>
  );
}