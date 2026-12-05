# 🛡️ `quaere-mcp`

Official **Model Context Protocol (MCP)** server for **Quaere** — analyze PDFs, scanned images, and text files inside **Claude Desktop, Cursor, Windsurf, or Antigravity** with **Zero-PII exposed to the LLM**.

---

## How Zero-PII MCP Works

In a standard MCP server, anything returned by a tool enters the LLM's context window. `quaere-mcp` splits the workflow into two local steps so **the LLM never sees real PII**:

1. **`quaere_read_document(file_path)`**: sends the PDF/image/text to Quaere (`/v1/redact`), keeps the decryption `mapping` strictly in local MCP memory, and returns **only** `redacted_text` (`[PERSON_1]`, `[SSN_1]`, `[DNI_1]`, `[IBAN_1]`) + `doc_id` to the AI.
2. **`quaere_save_result(doc_id, content, output_path)`**: the AI generates JSON/CSV/Markdown using those placeholders; `quaere-mcp` restores the real values locally and writes the decrypted file directly to `output_path` on your computer. The AI only receives `{ "saved_to": "...", "tokens_replaced": 5 }`.

Also includes **`quaere_list_sessions`** and **`quaere_audit_log`** (`audit_id` + `document_sha256` Zero-PII receipts).

---

## Setup in Claude Desktop / Cursor / Antigravity

Add this to `claude_desktop_config.json` (Claude Desktop) or `.cursor/mcp.json` (Cursor):

```json
{
  "mcpServers": {
    "quaere": {
      "command": "npx",
      "args": ["-y", "quaere-mcp"],
      "env": {
        "QUAERE_API_KEY": "pp_live_your_api_key_here",
        "QUAERE_API_URL": "https://quaere-production.up.railway.app",
        "QUAERE_DEFAULT_LANGUAGE": "en"
      }
    }
  }
}
```

### Local Development (before publishing to npm)

Build `quaere-mcp` first (`npm install && npm run build`) and point `args` to `dist/index.js`:

```json
{
  "mcpServers": {
    "quaere": {
      "command": "node",
      "args": ["C:/Users/Jose/Documents/Anonima/quaere-mcp/dist/index.js"],
      "env": {
        "QUAERE_API_KEY": "pp-dev-key-0001",
        "QUAERE_API_URL": "http://127.0.0.1:8000",
        "QUAERE_DEFAULT_LANGUAGE": "es"
      }
    }
  }
}
```

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `QUAERE_API_KEY` | Yes (in prod) | Your Quaere API key (`X-API-Key`). Falls back to `pp-dev-key-0001` only for `localhost`/`127.0.0.1`. |
| `QUAERE_API_URL` | No | Quaere backend URL (defaults to `https://quaere-production.up.railway.app`). |
| `QUAERE_DEFAULT_LANGUAGE` | No | Default language hint (`es` or `en`, defaults to `es`). |

