import { NextResponse } from "next/server";

const DEFAULT_PROXY_URL = "http://127.0.0.1:8000";

export function getPrivacyProxyUrl(): string {
  const raw = (
    process.env.QUAERE_API_URL ||
    process.env.PRIVACY_PROXY_URL ||
    process.env.NEXT_PUBLIC_PRIVACY_PROXY_URL ||
    DEFAULT_PROXY_URL
  )
    .trim()
    .replace(/\/+$/, "");

  if (!/^https?:\/\//i.test(raw)) {
    return `https://${raw}`;
  }
  return raw;
}

export function getPrivacyProxyApiKey(): string {
  const configured = (
    process.env.QUAERE_API_KEY ?? process.env.PRIVACY_PROXY_API_KEY
  )?.trim();
  if (configured) return configured;
  if (process.env.NODE_ENV === "production") {
    throw new Error("PRIVACY_PROXY_API_KEY es obligatoria en producción.");
  }
  return "pp-dev-key-0001";
}

export async function forwardToPrivacyProxy(
  path: string,
  init: RequestInit & { requireAuth?: boolean } = {},
): Promise<{ ok: boolean; status: number; data: unknown }> {
  const baseUrl = getPrivacyProxyUrl();
  const headers = new Headers(init.headers);

  if (init.requireAuth !== false) {
    try {
      headers.set("X-API-Key", getPrivacyProxyApiKey());
    } catch (err) {
      return {
        ok: false,
        status: 500,
        data: {
          detail:
            err instanceof Error
              ? err.message
              : "Falta configurar PRIVACY_PROXY_API_KEY.",
        },
      };
    }
  }

  try {
    const res = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });

    const contentType = res.headers.get("content-type") ?? "";
    const data = contentType.includes("application/json")
      ? await res.json()
      : { detail: await res.text() };

    return { ok: res.ok, status: res.status, data };
  } catch {
    return {
      ok: false,
      status: 502,
      data: {
        detail: `No se pudo conectar con la API de Quaere en ${baseUrl}. Arranca el backend Python (uvicorn app.main:app --port 8000).`,
      },
    };
  }
}

export function proxyJsonResponse(result: {
  status: number;
  data: unknown;
}): NextResponse {
  return NextResponse.json(result.data, { status: result.status });
}

