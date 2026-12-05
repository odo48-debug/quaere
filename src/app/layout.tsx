import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SiteFooter } from "@/components/site-footer";
import { SiteNav } from "@/components/site-nav";
import { LocaleProvider } from "@/lib/i18n";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Privacy Proxy — Reversible PII Anonymization for Enterprise LLMs",
    template: "%s · Privacy Proxy",
  },
  description:
    "Stateless Zero-Data Retention API that detects and masks sensitive PII (SSN, EIN, ABA Routing, DNI, NIE, CIF, IBAN, emails, phones) with reversible tokens before calling any LLM.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <body className="bg-slate-950 text-slate-100 antialiased">
        <LocaleProvider>
          <SiteNav />
          <main className="min-h-[70vh]">{children}</main>
          <SiteFooter />
        </LocaleProvider>
      </body>
    </html>
  );
}