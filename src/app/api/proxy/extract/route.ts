import { NextResponse } from "next/server";
import { forwardToPrivacyProxy, proxyJsonResponse } from "@/lib/privacy-proxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const BYOK_HEADERS = [
  "x-llm-provider",
  "x-llm-model",
  "x-llm-api-key",
  "x-llm-base-url",
] as const;

export async function POST(request: Request) {
  let incoming: FormData;
  try {
    incoming = await request.formData();
  } catch {
    return NextResponse.json(
      { detail: "Se esperaba multipart/form-data con el PDF o imagen." },
      { status: 400 },
    );
  }

  const file = incoming.get("file");
  if (!(file instanceof File)) {
    return NextResponse.json(
      { detail: "El campo 'file' es obligatorio." },
      { status: 422 },
    );
  }

  const outbound = new FormData();
  outbound.append("file", file, file.name);

  for (const field of [
    "template",
    "fields",
    "json_schema",
    "instructions",
    "output_format",
    "language",
    "entities",
    "burn_after_reading",
    "provider",
    "model",
    "llm_base_url",
    "llm_api_key",
  ] as const) {
    const val = incoming.get(field);
    if (typeof val === "string" && val.trim()) {
      outbound.append(field, val.trim());
    }
  }

  const headers: Record<string, string> = {};
  for (const h of BYOK_HEADERS) {
    const val = request.headers.get(h);
    if (val && val.trim()) {
      headers[h] = val.trim();
    }
  }

  const result = await forwardToPrivacyProxy("/v1/extract", {
    method: "POST",
    headers,
    body: outbound,
  });
  return proxyJsonResponse(result);
}
