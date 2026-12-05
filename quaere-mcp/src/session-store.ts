import path from "node:path";

export type LocalSessionRecord = {
  docId: string;
  kind: "local";
  sourcePath: string;
  sourceType: "pdf" | "image";
  mapping: Record<string, string>;
  entitiesCount: number;
  documentSha256?: string;
  createdAt: string;
};

export type VaultSessionRecord = {
  docId: string;
  kind: "vault";
  sourcePath: string;
  sourceType: "text";
  entitiesCount: number;
  createdAt: string;
};

export type SessionRecord = LocalSessionRecord | VaultSessionRecord;

const MAX_SESSIONS = 100;
const TOKEN_PATTERN = /\[[A-Z]+_\d+\]/g;

export class SessionStore {
  private readonly sessions = new Map<string, SessionRecord>();

  set(record: SessionRecord): void {
    if (this.sessions.has(record.docId)) {
      this.sessions.delete(record.docId);
    } else if (this.sessions.size >= MAX_SESSIONS) {
      const oldestKey = this.sessions.keys().next().value;
      if (oldestKey !== undefined) {
        this.sessions.delete(oldestKey);
      }
    }
    this.sessions.set(record.docId, record);
  }

  get(docId: string): SessionRecord | undefined {
    const record = this.sessions.get(docId);
    if (!record) return undefined;
    // Refresh LRU order
    this.sessions.delete(docId);
    this.sessions.set(docId, record);
    return record;
  }

  delete(docId: string): boolean {
    return this.sessions.delete(docId);
  }

  listSummaries(): Array<{
    doc_id: string;
    kind: "local" | "vault";
    file_name: string;
    source_type: string;
    entities_count: number;
    created_at: string;
  }> {
    return Array.from(this.sessions.values()).map((entry) => ({
      doc_id: entry.docId,
      kind: entry.kind,
      file_name: path.basename(entry.sourcePath),
      source_type: entry.sourceType,
      entities_count: entry.entitiesCount,
      created_at: entry.createdAt,
    }));
  }
}

export function rehydrateLocally(
  text: string,
  mapping: Record<string, string>,
): {
  restoredText: string;
  tokensReplaced: number;
  unresolvedTokens: string[];
} {
  let tokensReplaced = 0;
  const unresolvedSet = new Set<string>();

  const restoredText = text.replace(TOKEN_PATTERN, (token) => {
    if (Object.prototype.hasOwnProperty.call(mapping, token)) {
      tokensReplaced += 1;
      return mapping[token];
    }
    unresolvedSet.add(token);
    return token;
  });

  return {
    restoredText,
    tokensReplaced,
    unresolvedTokens: Array.from(unresolvedSet),
  };
}

export function validateOutputPath(outputPath: string, sourcePath?: string): string {
  if (!outputPath || !outputPath.trim()) {
    throw new Error("output_path must be a non-empty file path.");
  }

  const resolvedOutput = path.resolve(outputPath);

  if (sourcePath) {
    const resolvedSource = path.resolve(sourcePath);
    if (
      process.platform === "win32"
        ? resolvedOutput.toLowerCase() === resolvedSource.toLowerCase()
        : resolvedOutput === resolvedSource
    ) {
      throw new Error(
        "Refusing to overwrite the original source document directly. Choose a different output_path.",
      );
    }
  }

  const normalized = resolvedOutput.replace(/\\/g, "/");
  const lowerNormalized = normalized.toLowerCase();
  const baseName = path.basename(resolvedOutput).toLowerCase();

  if (
    baseName === ".env" ||
    baseName.startsWith(".env.") ||
    lowerNormalized.includes("/.git/") ||
    lowerNormalized.endsWith("/.git") ||
    lowerNormalized.includes("/.ssh/") ||
    lowerNormalized.endsWith("/.ssh")
  ) {
    throw new Error(
      `Refusing to write to protected path '${resolvedOutput}' (.env, .git, or .ssh paths are blocked).`,
    );
  }

  return resolvedOutput;
}

