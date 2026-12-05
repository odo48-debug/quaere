"use client";

import { useMemo } from "react";
import { ENTITY_COLORS, getEntityLabel, type BackendEntityInfo } from "@/lib/entities";
import type { Locale } from "@/lib/i18n";

export type RedactionViewMode = "bars" | "tokens" | "revealed";

const TOKEN_SPLIT_RE = /(\[[A-Z]+_\d+\])/g;
const IS_TOKEN_RE = /^\[[A-Z]+_\d+\]$/;

export interface RedactedDocumentProps {
  /** Text returned by Quaere containing deterministic placeholders like [PERSON_1], [DNI_1]. */
  redactedText: string;
  /** Local mapping of placeholder -> original real value. */
  mapping: Record<string, string>;
  /** Optional metadata per token (entity_type, score, occurrences). */
  entitiesFound?: Record<string, BackendEntityInfo>;
  /** Optional fallback map of token -> entity_type when entitiesFound isn't passed (e.g. demo). */
  tokenTypes?: Record<string, string>;
  /** Visual mode: "bars" (animated black redaction bars), "tokens" (AI tags), or "revealed" (original). */
  mode: RedactionViewMode;
  locale?: Locale;
  /** Optional click handler on individual tokens (e.g. toggle reveal). */
  onTokenClick?: (token: string) => void;
  /** Extra classes for the container. */
  className?: string;
}

export function RedactedDocument({
  redactedText,
  mapping,
  entitiesFound,
  tokenTypes,
  mode,
  locale = "es",
  onTokenClick,
  className = "",
}: RedactedDocumentProps) {
  const segments = useMemo(() => {
    type Segment =
      | { kind: "text"; text: string }
      | {
          kind: "token";
          token: string;
          original: string;
          entityType: string;
          occurrences?: number;
          index: number;
        };

    const acc = redactedText.split(TOKEN_SPLIT_RE).reduce<{
      list: Segment[];
      tokenCount: number;
    }>(
      (state, part) => {
        if (!IS_TOKEN_RE.test(part)) {
          state.list.push({ kind: "text", text: part });
          return state;
        }
        const original = mapping[part] ?? part;
        const entityType =
          entitiesFound?.[part]?.entity_type ??
          tokenTypes?.[part] ??
          part.slice(1, part.indexOf("_"));
        const occurrences = entitiesFound?.[part]?.occurrences;
        state.list.push({
          kind: "token",
          token: part,
          original,
          entityType,
          occurrences,
          index: state.tokenCount,
        });
        return { list: state.list, tokenCount: state.tokenCount + 1 };
      },
      { list: [], tokenCount: 0 },
    );

    return acc.list;
  }, [redactedText, mapping, entitiesFound, tokenTypes]);

  return (
    <div
      className={`whitespace-pre-wrap font-mono text-[12.5px] leading-[1.85] text-slate-200 ${className}`}
    >
      {segments.map((seg, i) => {
        if (seg.kind === "text") {
          return <span key={i}>{seg.text}</span>;
        }

        const color = ENTITY_COLORS[seg.entityType] ?? "#34d399";
        const label = getEntityLabel(seg.entityType, locale);
        const delayMs = Math.min(seg.index * 45, 720);

        if (mode === "tokens") {
          return (
            <span
              key={`${seg.token}-${i}`}
              onClick={onTokenClick ? () => onTokenClick(seg.token) : undefined}
              title={
                seg.occurrences
                  ? `${label} · ×${seg.occurrences}`
                  : `${label} · ${seg.token}`
              }
              className={`mx-0.5 inline-block rounded-md px-1.5 py-px align-baseline text-[0.92em] font-semibold transition ${
                onTokenClick ? "cursor-pointer hover:brightness-110" : ""
              }`}
              style={{
                backgroundColor: `${color}24`,
                color,
                border: `1px solid ${color}55`,
              }}
            >
              {seg.token}
            </span>
          );
        }

        const isRedacted = mode === "bars";

        return (
          <span
            key={`${seg.token}-${i}`}
            onClick={onTokenClick ? () => onTokenClick(seg.token) : undefined}
            title={
              isRedacted
                ? `${seg.token} (${label})`
                : `${label} · ${seg.token}`
            }
            className={`relative mx-0.5 inline-flex items-center rounded-[4px] px-1.5 py-px align-baseline transition-colors duration-300 ${
              onTokenClick ? "cursor-pointer" : ""
            }`}
            style={{
              backgroundColor: isRedacted ? "transparent" : `${color}22`,
              borderBottom: isRedacted ? "2px solid transparent" : `2px solid ${color}`,
            }}
          >
            {/* Original value determines exact natural width so layout never jumps */}
            <span
              className={`transition-opacity duration-300 ${
                isRedacted ? "select-none opacity-0" : "font-semibold text-white opacity-100"
              }`}
            >
              {seg.original}
            </span>

            {/* Animated declassified black redaction bar */}
            <span
              aria-hidden={!isRedacted}
              className={`pointer-events-none absolute inset-0 flex items-center justify-center overflow-hidden rounded-[4px] bg-slate-950 shadow-sm ring-1 ring-slate-700/90 transition-all duration-300 ease-out ${
                isRedacted ? "quaere-redact-bar scale-x-100 opacity-100" : "scale-x-0 opacity-0"
              }`}
              style={{
                transformOrigin: isRedacted ? "left center" : "right center",
                animationDelay: isRedacted ? `${delayMs}ms` : "0ms",
                borderLeft: `3px solid ${color}`,
              }}
            >
              <span
                className="truncate px-1 text-[10px] font-bold tracking-wider opacity-80"
                style={{ color }}
              >
                {seg.token}
              </span>
            </span>
          </span>
        );
      })}
    </div>
  );
}

