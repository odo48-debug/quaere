import { NextResponse } from "next/server";
import { forwardToPrivacyProxy } from "@/lib/privacy-proxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const [usageRes, healthRes] = await Promise.all([
    forwardToPrivacyProxy("/v1/usage/me", { method: "GET" }),
    forwardToPrivacyProxy("/health", { method: "GET", requireAuth: false }),
  ]);

  if (!usageRes.ok) {
    return NextResponse.json(usageRes.data, { status: usageRes.status });
  }

  return NextResponse.json({
    generatedAt: Date.now(),
    health: healthRes.ok ? healthRes.data : null,
    ...(usageRes.data as Record<string, unknown>),
  });
}

