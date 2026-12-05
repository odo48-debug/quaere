import { forwardToPrivacyProxy, proxyJsonResponse } from "@/lib/privacy-proxy";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function DELETE(
  _request: Request,
  context: { params: Promise<{ sessionId: string }> },
) {
  const { sessionId } = await context.params;
  const result = await forwardToPrivacyProxy(
    `/v1/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
  );
  return proxyJsonResponse(result);
}

