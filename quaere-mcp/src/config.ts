export type SupportedLanguage = "es" | "en";

export interface QuaereConfig {
  apiUrl: string;
  apiKey: string;
  defaultLanguage: SupportedLanguage;
}

const DEFAULT_API_URL = "https://quaere-production.up.railway.app";
const DEV_DEFAULT_API_KEY = "pp-dev-key-0001";

function isLoopbackUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1";
  } catch {
    return /^(https?:\/\/)?(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(url);
  }
}

export function normalizeApiUrl(rawUrl?: string): string {
  const trimmed = (rawUrl ?? "").trim().replace(/\/+$/, "");
  const target = trimmed || DEFAULT_API_URL;
  if (/^https?:\/\//i.test(target)) {
    return target;
  }
  const scheme = isLoopbackUrl(target) ? "http://" : "https://";
  return `${scheme}${target}`;
}

export function resolveQuaereConfig(
  env: Record<string, string | undefined> = process.env,
): QuaereConfig {
  const apiUrl = normalizeApiUrl(env.QUAERE_API_URL || env.PRIVACY_PROXY_URL);
  const configuredKey = (env.QUAERE_API_KEY || env.PRIVACY_PROXY_API_KEY || "").trim();

  let apiKey = configuredKey;
  if (!apiKey) {
    if (isLoopbackUrl(apiUrl)) {
      apiKey = DEV_DEFAULT_API_KEY;
    } else {
      throw new Error(
        "Missing QUAERE_API_KEY environment variable. Set QUAERE_API_KEY in your MCP client config (claude_desktop_config.json / .cursor/mcp.json).",
      );
    }
  }

  const defaultLanguage: SupportedLanguage =
    env.QUAERE_DEFAULT_LANGUAGE?.trim().toLowerCase() === "en" ? "en" : "es";

  return {
    apiUrl,
    apiKey,
    defaultLanguage,
  };
}

