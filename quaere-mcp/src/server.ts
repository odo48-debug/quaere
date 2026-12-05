import fs from "node:fs/promises";
import path from "node:path";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { resolveQuaereConfig, type QuaereConfig, type SupportedLanguage } from "./config.js";
import {
  rehydrateLocally,
  SessionStore,
  validateOutputPath,
} from "./session-store.js";

const BINARY_EXTENSIONS = new Set([
  ".pdf",
  ".png",
  ".jpg",
  ".jpeg",
  ".webp",
  ".tiff",
  ".tif",
  ".bmp",
]);

const TEXT_EXTENSIONS = new Set([
  ".txt",
  ".md",
  ".csv",
  ".json",
  ".xml",
  ".html",
  ".htm",
  ".log",
  ".yaml",
  ".yml",
]);

const MIME_BY_EXTENSION: Record<string, string> = {
  ".pdf": "application/pdf",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".tiff": "image/tiff",
  ".tif": "image/tiff",
  ".bmp": "image/bmp",
};

type RedactDocumentApiResponse = {
  redacted_text: string;
  mapping: Record<string, string>;
  source_type: "pdf" | "image";
  ocr_engine: string;
  ocr_pages: number;
  pages: Array<{ page: number; characters: number; entities: number }>;
  entities_found: Record<
    string,
    { entity_type: string; score: number; occurrences: number; length: number }
  >;
  audit_id: string;
  document_sha256: string;
  usage: {
    characters_processed: number;
    entities_redacted: number;
    pages_processed: number;
    processing_time_ms: number;
  };
};

type RedactTextApiResponse = {
  session_id: string;
  redacted_text: string;
  entities_found: Record<
    string,
    { entity_type: string; score: number; occurrences: number; length: number }
  >;
  usage: {
    characters_processed: number;
    entities_redacted: number;
    pages_processed: number;
    processing_time_ms: number;
  };
};

type RehydrateApiResponse = {
  session_id: string;
  text: string;
  tokens_replaced: number;
  session_status: string;
};

async function parseErrorDetail(res: Response): Promise<string> {
  const text = await res.text();
  try {
    const json = JSON.parse(text) as { detail?: unknown };
    if (json && typeof json.detail === "string") {
      return json.detail;
    }
  } catch {
    // Non-JSON error body
  }
  return text || `HTTP ${res.status}`;
}

function summarizeEntities(
  entitiesFound: Record<string, { entity_type: string; occurrences: number }>,
): string {
  const entries = Object.entries(entitiesFound);
  if (entries.length === 0) return "None detected.";
  return entries
    .map(([token, info]) => `${token} (${info.entity_type}, x${info.occurrences})`)
    .join(", ");
}

export function createQuaereMcpServer(overrideConfig?: QuaereConfig): {
  server: McpServer;
  store: SessionStore;
  config: QuaereConfig;
} {
  const config = overrideConfig ?? resolveQuaereConfig();
  const store = new SessionStore();

  const server = new McpServer({
    name: "quaere-mcp",
    version: "1.0.0",
  });

  // 1) quaere_read_document
  server.registerTool(
    "quaere_read_document",
    {
      title: "Read Document (Zero-PII)",
      description:
        "Reads a local PDF, image scan (PNG/JPG/WEBP/TIFF/BMP), or text file through Quaere to mask all sensitive PII (SSN, EIN, ABA Routing, DNI, NIE, CIF, IBAN, names, addresses, emails, phones) BEFORE it enters your context window. Keeps the decryption mapping strictly inside local MCP memory and returns only placeholder-masked text plus a doc_id. Always pass that doc_id to quaere_save_result when writing output files.",
      inputSchema: {
        file_path: z
          .string()
          .min(1)
          .describe("Path to the local PDF, image, or text file to analyze."),
        language: z
          .enum(["es", "en"])
          .optional()
          .describe("Document language hint: 'es' (Spanish/EU) or 'en' (English/US)."),
        entities: z
          .array(z.string())
          .optional()
          .describe("Optional subset of PII entity types to mask (e.g. ['US_SSN','PERSON'])."),
      },
    },
    async ({ file_path, language, entities }) => {
      try {
        const resolvedPath = path.resolve(file_path);
        const stat = await fs.stat(resolvedPath);
        if (!stat.isFile()) {
          return {
            isError: true,
            content: [{ type: "text", text: `Error: '${resolvedPath}' is not a regular file.` }],
          };
        }

        const ext = path.extname(resolvedPath).toLowerCase();
        const effectiveLang: SupportedLanguage = language ?? config.defaultLanguage;

        if (BINARY_EXTENSIONS.has(ext)) {
          const bytes = await fs.readFile(resolvedPath);
          const mime = MIME_BY_EXTENSION[ext] ?? "application/octet-stream";
          const form = new FormData();
          form.append("file", new Blob([bytes], { type: mime }), path.basename(resolvedPath));
          form.append("language", effectiveLang);
          if (entities && entities.length > 0) {
            form.append("entities", entities.join(","));
          }

          const res = await fetch(`${config.apiUrl}/v1/redact`, {
            method: "POST",
            headers: { "X-API-Key": config.apiKey },
            body: form,
          });
          if (!res.ok) {
            const detail = await parseErrorDetail(res);
            return {
              isError: true,
              content: [
                {
                  type: "text",
                  text: `Quaere API error (${res.status}) calling /v1/redact: ${detail}`,
                },
              ],
            };
          }

          const data = (await res.json()) as RedactDocumentApiResponse;
          const docId = data.audit_id;
          store.set({
            docId,
            kind: "local",
            sourcePath: resolvedPath,
            sourceType: data.source_type,
            mapping: data.mapping ?? {},
            entitiesCount: data.usage.entities_redacted,
            documentSha256: data.document_sha256,
            createdAt: new Date().toISOString(),
          });

          const entitySummary = summarizeEntities(data.entities_found ?? {});
          const outputText = [
            `Quaere Zero-PII Document Read`,
            `doc_id: ${docId}`,
            `file: ${path.basename(resolvedPath)} (${data.source_type.toUpperCase()}, OCR: ${data.ocr_engine}, pages: ${data.usage.pages_processed})`,
            `entities_masked: ${data.usage.entities_redacted} [${entitySummary}]`,
            `document_sha256: ${data.document_sha256}`,
            ``,
            `INSTRUCTIONS FOR AI:`,
            `- All sensitive PII has been replaced by deterministic placeholders (e.g. [PERSON_1], [SSN_1], [DNI_1]).`,
            `- Keep placeholders EXACTLY as written (brackets, uppercase, index). Never guess or alter them.`,
            `- When saving the final output for the user, pass doc_id="${docId}" and your content with placeholders to quaere_save_result — Quaere will restore real PII directly onto the user's disk without exposing it to you.`,
            ``,
            `--- REDACTED TEXT ---`,
            data.redacted_text,
          ].join("\n");

          return {
            content: [{ type: "text", text: outputText }],
          };
        }

        if (TEXT_EXTENSIONS.has(ext) || ext === "") {
          const text = await fs.readFile(resolvedPath, "utf-8");
          if (!text.trim()) {
            return {
              isError: true,
              content: [{ type: "text", text: `Error: '${resolvedPath}' is empty.` }],
            };
          }

          const res = await fetch(`${config.apiUrl}/v1/redact/text`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-API-Key": config.apiKey,
            },
            body: JSON.stringify({
              text,
              language: effectiveLang,
              ...(entities && entities.length > 0 ? { entities } : {}),
            }),
          });
          if (!res.ok) {
            const detail = await parseErrorDetail(res);
            return {
              isError: true,
              content: [
                {
                  type: "text",
                  text: `Quaere API error (${res.status}) calling /v1/redact/text: ${detail}`,
                },
              ],
            };
          }

          const data = (await res.json()) as RedactTextApiResponse;
          const docId = data.session_id;
          store.set({
            docId,
            kind: "vault",
            sourcePath: resolvedPath,
            sourceType: "text",
            entitiesCount: data.usage.entities_redacted,
            createdAt: new Date().toISOString(),
          });

          const entitySummary = summarizeEntities(data.entities_found ?? {});
          const outputText = [
            `Quaere Zero-PII Text Read`,
            `doc_id: ${docId}`,
            `file: ${path.basename(resolvedPath)} (TEXT)`,
            `entities_masked: ${data.usage.entities_redacted} [${entitySummary}]`,
            ``,
            `INSTRUCTIONS FOR AI:`,
            `- Preserve all bracketed placeholders EXACTLY as shown.`,
            `- Pass doc_id="${docId}" to quaere_save_result to save the rehydrated output directly to the user's disk.`,
            ``,
            `--- REDACTED TEXT ---`,
            data.redacted_text,
          ].join("\n");

          return {
            content: [{ type: "text", text: outputText }],
          };
        }

        return {
          isError: true,
          content: [
            {
              type: "text",
              text: `Unsupported file extension '${ext}'. Supported: PDF, PNG, JPG, WEBP, TIFF, BMP, TXT, MD, CSV, JSON, XML, HTML, YAML.`,
            },
          ],
        };
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        return {
          isError: true,
          content: [{ type: "text", text: `Failed to read document with Quaere: ${msg}` }],
        };
      }
    },
  );

  // 2) quaere_save_result
  server.registerTool(
    "quaere_save_result",
    {
      title: "Save Rehydrated Output Locally",
      description:
        "Replaces masked Quaere placeholders ([PERSON_1], [SSN_1], [DNI_1], etc.) with the original PII values inside local MCP memory and writes the final file directly to output_path on the user's disk. Returns only safe metadata (never returns decrypted PII back to the LLM).",
      inputSchema: {
        doc_id: z
          .string()
          .min(1)
          .describe("The doc_id returned by quaere_read_document."),
        content: z
          .string()
          .min(1)
          .describe("Your generated JSON, CSV, Markdown, or text containing Quaere placeholders."),
        output_path: z
          .string()
          .min(1)
          .describe("Destination file path on the user's computer where the restored result will be saved."),
        keep_session: z
          .boolean()
          .optional()
          .describe("Set true if you need to call quaere_save_result multiple times for the same doc_id (default: false, burns mapping after saving)."),
      },
    },
    async ({ doc_id, content, output_path, keep_session }) => {
      try {
        const session = store.get(doc_id);
        const keep = keep_session === true;

        if (!session && !doc_id.startsWith("sess_")) {
          return {
            isError: true,
            content: [
              {
                type: "text",
                text: `Unknown or burned doc_id '${doc_id}'. Read the document again with quaere_read_document.`,
              },
            ],
          };
        }

        const safeOutputPath = validateOutputPath(output_path, session?.sourcePath);

        let restoredText = "";
        let tokensReplaced = 0;
        let unresolvedTokens: string[] = [];
        let sessionStatus = keep ? "active" : "burned";

        if (session && session.kind === "local") {
          const res = rehydrateLocally(content, session.mapping);
          restoredText = res.restoredText;
          tokensReplaced = res.tokensReplaced;
          unresolvedTokens = res.unresolvedTokens;
          if (!keep) {
            store.delete(doc_id);
          }
        } else {
          const res = await fetch(`${config.apiUrl}/v1/rehydrate`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-API-Key": config.apiKey,
            },
            body: JSON.stringify({
              session_id: doc_id,
              text: content,
              burn_after_reading: !keep,
            }),
          });
          if (!res.ok) {
            const detail = await parseErrorDetail(res);
            return {
              isError: true,
              content: [
                {
                  type: "text",
                  text: `Quaere API error (${res.status}) calling /v1/rehydrate: ${detail}`,
                },
              ],
            };
          }
          const data = (await res.json()) as RehydrateApiResponse;
          restoredText = data.text;
          tokensReplaced = data.tokens_replaced;
          sessionStatus = data.session_status;
          const remaining = restoredText.match(/\[[A-Z]+_\d+\]/g) ?? [];
          unresolvedTokens = Array.from(new Set(remaining));
          if (!keep) {
            store.delete(doc_id);
          }
        }

        await fs.mkdir(path.dirname(safeOutputPath), { recursive: true });
        await fs.writeFile(safeOutputPath, restoredText, "utf-8");
        const bytesWritten = Buffer.byteLength(restoredText, "utf-8");

        return {
          content: [
            {
              type: "text",
              text: JSON.stringify(
                {
                  saved_to: safeOutputPath,
                  bytes_written: bytesWritten,
                  tokens_replaced: tokensReplaced,
                  unresolved_tokens: unresolvedTokens,
                  session_status: sessionStatus,
                  note: "Original PII values were restored locally on disk and withheld from LLM context.",
                },
                null,
                2,
              ),
            },
          ],
        };
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        return {
          isError: true,
          content: [{ type: "text", text: `Failed to save rehydrated result: ${msg}` }],
        };
      }
    },
  );

  // 3) quaere_list_sessions
  server.registerTool(
    "quaere_list_sessions",
    {
      title: "List Active Local Sessions",
      description:
        "Lists active Quaere document sessions currently held in local MCP memory (doc_id, file name, entity count). Never reveals any PII.",
      inputSchema: {},
    },
    async () => {
      const sessions = store.listSummaries();
      return {
        content: [
          {
            type: "text",
            text: JSON.stringify({ active_sessions: sessions }, null, 2),
          },
        ],
      };
    },
  );

  // 4) quaere_audit_log
  server.registerTool(
    "quaere_audit_log",
    {
      title: "Zero-PII Audit Log & Health",
      description:
        "Fetches recent Zero-PII cryptographic audit receipts (audit_id, document_sha256, masked counts, timings) and engine health from the Quaere API.",
      inputSchema: {
        limit: z
          .number()
          .int()
          .min(1)
          .max(50)
          .optional()
          .describe("Maximum number of recent audit receipts to return (1-50, default 10)."),
      },
    },
    async ({ limit }) => {
      try {
        const count = limit ?? 10;
        const [auditRes, healthRes] = await Promise.all([
          fetch(`${config.apiUrl}/v1/audit?limit=${count}`, {
            method: "GET",
            headers: { "X-API-Key": config.apiKey },
          }),
          fetch(`${config.apiUrl}/health`, { method: "GET" }),
        ]);

        if (!auditRes.ok) {
          const detail = await parseErrorDetail(auditRes);
          return {
            isError: true,
            content: [
              {
                type: "text",
                text: `Quaere API error (${auditRes.status}) fetching /v1/audit: ${detail}`,
              },
            ],
          };
        }

        const auditData = await auditRes.json();
        const healthData = healthRes.ok ? await healthRes.json() : null;

        return {
          content: [
            {
              type: "text",
              text: JSON.stringify(
                {
                  api_url: config.apiUrl,
                  health: healthData,
                  audit: auditData,
                },
                null,
                2,
              ),
            },
          ],
        };
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        return {
          isError: true,
          content: [{ type: "text", text: `Failed to query Quaere audit log: ${msg}` }],
        };
      }
    },
  );

  return { server, store, config };
}

