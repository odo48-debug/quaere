import { forwardToPrivacyProxy, proxyJsonResponse } from "@/lib/privacy-proxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const result = await forwardToPrivacyProxy("/health", {
    method: "GET",
    requireAuth: false,
  });
  return proxyJsonResponse(result);
}

