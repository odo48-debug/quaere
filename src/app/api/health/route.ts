import { getDb, isDatabaseConfigured } from "@/db";
import { forwardToPrivacyProxy } from "@/lib/privacy-proxy";
import { sql } from "drizzle-orm";

export const dynamic = "force-dynamic";

export async function GET() {
  const proxyRes = await forwardToPrivacyProxy("/health", {
    method: "GET",
    requireAuth: false,
  });

  let dbStatus: "ok" | "error" | "not_configured" = "not_configured";
  if (isDatabaseConfigured()) {
    try {
      await getDb().execute(sql`select 1`);
      dbStatus = "ok";
    } catch {
      dbStatus = "error";
    }
  }

  const ok = proxyRes.ok && dbStatus !== "error";
  return Response.json(
    {
      ok,
      proxy: proxyRes.ok ? "ok" : "unavailable",
      database: dbStatus,
    },
    { status: ok ? 200 : 503 },
  );
}
