import type { ReactNode } from "react";
import { ENTITY_COLORS, type BackendEntityInfo } from "@/lib/entities";
import type { AnalyzedHit } from "@/lib/demo-pii";

function colorFor(type: string): string {
  return ENTITY_COLORS[type] ?? "#94a3b8";
}

/** Texto original con las entidades detectadas resaltadas por tipo. */
export function HighlightedText({ text, hits }: { text: string; hits: AnalyzedHit[] }) {
  const parts: ReactNode[] = [];
  let cursor = 0;
  const sorted = [...hits].sort((a, b) => a.start - b.start);
  sorted.forEach((hit, index) => {
    if (hit.start > cursor) parts.push(text.slice(cursor, hit.start));
    const color = colorFor(hit.type);
    parts.push(
      <span
        key={`${hit.token}-${index}`}
        title={`${hit.type} → ${hit.token} (score ${hit.score})`}
        className="rounded px-1 py-px font-medium text-slate-100"
        style={{
          backgroundColor: `${color}30`,
          borderBottom: `2px solid ${color}`,
        }}
      >
        {hit.value}
      </span>,
    );
    cursor = hit.end;
  });
  if (cursor < text.length) parts.push(text.slice(cursor));
  return <>{parts}</>;
}

/** Texto redactado con los tokens mostrados como chips de colores. */
export function TokenizedText({ text, hits }: { text: string; hits: AnalyzedHit[] }) {
  const parts: ReactNode[] = [];
  let cursor = 0;
  const sorted = [...hits].sort((a, b) => a.start - b.start);
  sorted.forEach((hit, index) => {
    if (hit.start > cursor) parts.push(text.slice(cursor, hit.start));
    const color = colorFor(hit.type);
    parts.push(
      <span
        key={`${hit.token}-${index}`}
        title={hit.type}
        className="mx-px rounded-md px-1.5 py-px font-mono text-[0.92em] font-semibold"
        style={{
          backgroundColor: `${color}26`,
          color,
          border: `1px solid ${color}55`,
        }}
      >
        {hit.token}
      </span>,
    );
    cursor = hit.end;
  });
  if (cursor < text.length) parts.push(text.slice(cursor));
  return <>{parts}</>;
}

const TOKEN_PATTERN = /(\[[A-Z]+_\d+\])/g;

/** Renderiza el texto ya anonimizado por el backend destacando los tokens `[TIPO_n]`. */
export function RedactedTokensText({
  redactedText,
  entitiesFound,
}: {
  redactedText: string;
  entitiesFound: Record<string, BackendEntityInfo>;
}) {
  const segments = redactedText.split(TOKEN_PATTERN);
  return (
    <>
      {segments.map((segment, index) => {
        const info = entitiesFound[segment];
        if (!info && !/^\[[A-Z]+_\d+\]$/.test(segment)) {
          return <span key={index}>{segment}</span>;
        }
        const entityType = info?.entity_type ?? segment.slice(1, segment.indexOf("_"));
        const color = colorFor(entityType);
        return (
          <span
            key={`${segment}-${index}`}
            title={
              info
                ? `${info.entity_type} · score ${info.score} · ${info.occurrences} apariciones`
                : entityType
            }
            className="mx-px rounded-md px-1.5 py-px font-mono text-[0.92em] font-semibold"
            style={{
              backgroundColor: `${color}26`,
              color,
              border: `1px solid ${color}55`,
            }}
          >
            {segment}
          </span>
        );
      })}
    </>
  );
}
