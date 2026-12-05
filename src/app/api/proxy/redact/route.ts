import { NextResponse } from "next/server";
import { forwardToPrivacyProxy, proxyJsonResponse } from "@/lib/privacy-proxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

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
  for (const field of ["language", "entities"] as const) {
    const val = incoming.get(field);
    if (typeof val === "string" && val.trim()) {
      outbound.append(field, val.trim());
    }
  }

  const result = await forwardToPrivacyProxy("/v1/redact", {
    method: "POST",
    body: outbound,
  });
  return proxyJsonResponse(result);
}

