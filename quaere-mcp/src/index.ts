#!/usr/bin/env node

import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createQuaereMcpServer } from "./server.js";

async function main(): Promise<void> {
  const { server } = createQuaereMcpServer();
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch((err) => {
  const message = err instanceof Error ? err.message : String(err);
  console.error(`[quaere-mcp] Fatal error: ${message}`);
  process.exit(1);
});

