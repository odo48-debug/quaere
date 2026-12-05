import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SiteFooter } from "@/components/site-footer";
import { SiteNav } from "@/components/site-nav";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Privacy Proxy — Anonimización reversible de PII para LLMs",
    template: "%s · Privacy Proxy",
  },
  description:
    "API que detecta y pseudonimiza datos personales sensibles (DNI, NIE, CIF, IBAN, emails, teléfonos) con tokens reversibles antes de enviarlos a un LLM. Vault cifrado AES-256-GCM con TTL.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <body className="bg-slate-950 text-slate-100 antialiased">
        <SiteNav />
        <main className="min-h-[70vh]">{children}</main>
        <SiteFooter />
      </body>
    </html>
  );
}