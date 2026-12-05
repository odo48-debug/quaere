import assert from "node:assert/strict";
import fs from "node:fs/promises";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { InMemoryTransport } from "@modelcontextprotocol/sdk/inMemory.js";
import { resolveQuaereConfig } from "../dist/config.js";
import { createQuaereMcpServer } from "../dist/server.js";
import { validateOutputPath } from "../dist/session-store.js";

function readRequestBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on("data", (chunk) => chunks.push(chunk));
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

async function startMockQuaereApi() {
  const vault = new Map();
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url ?? "/", "http://127.0.0.1");

    if (req.method === "GET" && url.pathname === "/health") {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ status: "ok", service: "Quaere", ocr: { engine: "rapidocr" } }));
      return;
    }

    if (req.headers["x-api-key"] !== "test-quaere-key") {
      res.writeHead(401, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ detail: "Invalid API key" }));
      return;
    }

    if (req.method === "POST" && url.pathname === "/v1/redact") {
      await readRequestBody(req);
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          redacted_text: "Taxpayer: [PERSON_1]\nSSN: [SSN_1]\nEIN: [EIN_1]",
          mapping: {
            "[PERSON_1]": "Michael R. Carter",
            "[SSN_1]": "123-45-6789",
            "[EIN_1]": "94-1687665",
          },
          source_type: "pdf",
          ocr_engine: "pymupdf",
          ocr_pages: 0,
          pages: [{ page: 1, characters: 120, entities: 3 }],
          entities_found: {
            "[PERSON_1]": { entity_type: "PERSON", score: 0.9, occurrences: 1, length: 17 },
            "[SSN_1]": { entity_type: "US_SSN", score: 0.99, occurrences: 1, length: 11 },
            "[EIN_1]": { entity_type: "US_EIN", score: 0.96, occurrences: 1, length: 10 },
          },
          audit_id: "aud_test_pdf_001",
          document_sha256: "abc123def456",
          usage: {
            characters_processed: 120,
            entities_redacted: 3,
            pages_processed: 1,
            processing_time_ms: 4.2,
          },
        }),
      );
      return;
    }

    if (req.method === "POST" && url.pathname === "/v1/redact/text") {
      await readRequestBody(req);
      vault.set("sess_test_txt_001", {
        "[PERSON_1]": "Ana Ejemplo Ruiz",
        "[DNI_1]": "12345678Z",
      });
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          session_id: "sess_test_txt_001",
          redacted_text: "Cliente [PERSON_1] con DNI [DNI_1].",
          entities_found: {
            "[PERSON_1]": { entity_type: "PERSON", score: 0.9, occurrences: 1, length: 16 },
            "[DNI_1]": { entity_type: "ES_DNI", score: 0.99, occurrences: 1, length: 9 },
          },
          usage: {
            characters_processed: 42,
            entities_redacted: 2,
            pages_processed: 0,
            processing_time_ms: 2.1,
          },
        }),
      );
      return;
    }

    if (req.method === "POST" && url.pathname === "/v1/rehydrate") {
      const raw = (await readRequestBody(req)).toString("utf-8");
      const body = JSON.parse(raw);
      const map = vault.get(body.session_id);
      if (!map) {
        res.writeHead(404, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ detail: "Session not found" }));
        return;
      }
      let replaced = 0;
      const text = String(body.text).replace(/\[[A-Z]+_\d+\]/g, (tok) => {
        if (tok in map) {
          replaced += 1;
          return map[tok];
        }
        return tok;
      });
      if (body.burn_after_reading !== false) {
        vault.delete(body.session_id);
      }
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          session_id: body.session_id,
          text,
          tokens_replaced: replaced,
          session_status: body.burn_after_reading !== false ? "burned" : "active",
        }),
      );
      return;
    }

    if (req.method === "GET" && url.pathname === "/v1/audit") {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify({
          receipts: [
            {
              audit_id: "aud_test_pdf_001",
              document_sha256: "abc123def456",
              zero_pii_sent: true,
            },
          ],
        }),
      );
      return;
    }

    res.writeHead(404, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ detail: "Not found" }));
  });

  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  const baseUrl = `http://127.0.0.1:${address.port}`;
  return { server, baseUrl };
}

test("quaere-mcp exposes all 4 tools and enforces Zero-PII end-to-end", async () => {
  const { server: apiServer, baseUrl } = await startMockQuaereApi();
  const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), "quaere-mcp-test-"));

  try {
    const config = resolveQuaereConfig({
      QUAERE_API_URL: baseUrl,
      QUAERE_API_KEY: "test-quaere-key",
      QUAERE_DEFAULT_LANGUAGE: "en",
    });

    const { server: mcpServer } = createQuaereMcpServer(config);
    const client = new Client({ name: "quaere-test-client", version: "1.0.0" });
    const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
    await Promise.all([mcpServer.connect(serverTransport), client.connect(clientTransport)]);

    try {
      const toolsList = await client.listTools();
      const toolNames = toolsList.tools.map((t) => t.name).sort();
      assert.deepEqual(toolNames, [
        "quaere_audit_log",
        "quaere_list_sessions",
        "quaere_read_document",
        "quaere_save_result",
      ]);

      // 1) Binary PDF flow (/v1/redact + local rehydration)
      const pdfPath = path.join(tmpDir, "w9_sample.pdf");
      await fs.writeFile(pdfPath, "%PDF-1.4\n%Mock PDF content");

      const readPdfRes = await client.callTool({
        name: "quaere_read_document",
        arguments: { file_path: pdfPath, language: "en" },
      });
      assert.notEqual(readPdfRes.isError, true);
      const readPdfText = readPdfRes.content[0].text;
      assert.match(readPdfText, /doc_id: aud_test_pdf_001/);
      assert.match(readPdfText, /\[PERSON_1\]/);
      assert.match(readPdfText, /\[SSN_1\]/);
      // Critical Zero-PII assertion: raw PII must NEVER enter the LLM context
      assert.equal(readPdfText.includes("Michael R. Carter"), false);
      assert.equal(readPdfText.includes("123-45-6789"), false);
      assert.equal(readPdfText.includes("94-1687665"), false);

      // List active sessions -> still no PII
      const listRes = await client.callTool({
        name: "quaere_list_sessions",
        arguments: {},
      });
      const listText = listRes.content[0].text;
      assert.match(listText, /aud_test_pdf_001/);
      assert.equal(listText.includes("Michael R. Carter"), false);

      // Save rehydrated output directly to disk
      const jsonOutPath = path.join(tmpDir, "nested", "w9_extracted.json");
      const savePdfRes = await client.callTool({
        name: "quaere_save_result",
        arguments: {
          doc_id: "aud_test_pdf_001",
          content: JSON.stringify({
            taxpayer: "[PERSON_1]",
            ssn: "[SSN_1]",
            ein: "[EIN_1]",
          }),
          output_path: jsonOutPath,
        },
      });
      assert.notEqual(savePdfRes.isError, true);
      const savePdfText = savePdfRes.content[0].text;
      const saveMeta = JSON.parse(savePdfText);
      assert.equal(saveMeta.tokens_replaced, 3);
      assert.deepEqual(saveMeta.unresolved_tokens, []);
      assert.equal(saveMeta.session_status, "burned");
      // Critical Zero-PII assertion: tool response still contains ZERO raw PII
      assert.equal(savePdfText.includes("Michael R. Carter"), false);
      assert.equal(savePdfText.includes("123-45-6789"), false);

      // Verify restored values ARE written cleanly on user's local disk
      const diskJson = JSON.parse(await fs.readFile(jsonOutPath, "utf-8"));
      assert.deepEqual(diskJson, {
        taxpayer: "Michael R. Carter",
        ssn: "123-45-6789",
        ein: "94-1687665",
      });

      // 2) Plain-text flow (/v1/redact/text + /v1/rehydrate)
      const txtPath = path.join(tmpDir, "contrato.txt");
      await fs.writeFile(txtPath, "Cliente Ana Ejemplo Ruiz con DNI 12345678Z.", "utf-8");

      const readTxtRes = await client.callTool({
        name: "quaere_read_document",
        arguments: { file_path: txtPath, language: "es" },
      });
      assert.notEqual(readTxtRes.isError, true);
      const readTxtText = readTxtRes.content[0].text;
      assert.match(readTxtText, /doc_id: sess_test_txt_001/);
      assert.equal(readTxtText.includes("Ana Ejemplo Ruiz"), false);
      assert.equal(readTxtText.includes("12345678Z"), false);

      const txtOutPath = path.join(tmpDir, "resumen.md");
      const saveTxtRes = await client.callTool({
        name: "quaere_save_result",
        arguments: {
          doc_id: "sess_test_txt_001",
          content: "- Titular: [PERSON_1]\n- DNI: [DNI_1]\n",
          output_path: txtOutPath,
        },
      });
      assert.notEqual(saveTxtRes.isError, true);
      const diskMd = await fs.readFile(txtOutPath, "utf-8");
      assert.equal(diskMd, "- Titular: Ana Ejemplo Ruiz\n- DNI: 12345678Z\n");

      // 3) Audit log tool
      const auditRes = await client.callTool({
        name: "quaere_audit_log",
        arguments: { limit: 5 },
      });
      assert.notEqual(auditRes.isError, true);
      assert.match(auditRes.content[0].text, /aud_test_pdf_001/);
    } finally {
      await Promise.all([client.close(), mcpServer.close()]);
    }
  } finally {
    await fs.rm(tmpDir, { recursive: true, force: true });
    await new Promise((resolve) => apiServer.close(resolve));
  }
});

test("validateOutputPath blocks overwriting source file and protected paths", () => {
  const src = path.resolve("sample.pdf");
  assert.throws(() => validateOutputPath(src, src), /Refusing to overwrite/);
  assert.throws(() => validateOutputPath(".env"), /protected path/);
  assert.throws(() => validateOutputPath(path.join("repo", ".git", "config")), /protected path/);
  assert.throws(() => validateOutputPath(path.join("home", ".ssh", "authorized_keys")), /protected path/);
});

