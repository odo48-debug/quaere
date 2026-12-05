/** Shared entity metadata, ES/US document templates, and API types aligned with privacy-proxy. */

export const ENTITY_COLORS: Record<string, string> = {
  ES_DNI: "#34d399",
  ES_NIE: "#a3e635",
  ES_CIF: "#22d3ee",
  EU_IBAN: "#2dd4bf",
  IBAN_CODE: "#2dd4bf",
  ES_CCC: "#fb923c",
  US_SSN: "#34d399",
  US_ITIN: "#a3e635",
  US_EIN: "#22d3ee",
  US_ABA_ROUTING: "#2dd4bf",
  US_PHONE: "#fb7185",
  PERSON: "#38bdf8",
  LOCATION: "#a78bfa",
  EMAIL: "#fbbf24",
  PHONE_NUMBER: "#fb7185",
  ES_PHONE: "#fb7185",
  CREDIT_CARD: "#818cf8",
  URL: "#60a5fa",
  IP_ADDRESS: "#f472b6",
};

export const ENTITY_LABELS: Record<string, string> = {
  ES_DNI: "DNI",
  ES_NIE: "NIE",
  ES_CIF: "CIF",
  EU_IBAN: "IBAN",
  IBAN_CODE: "IBAN",
  ES_CCC: "CCC",
  US_SSN: "SSN (EE. UU.)",
  US_ITIN: "ITIN (EE. UU.)",
  US_EIN: "EIN (EE. UU.)",
  US_ABA_ROUTING: "ABA Routing",
  US_PHONE: "Teléfono EE. UU.",
  PERSON: "Persona",
  LOCATION: "Dirección / Lugar",
  EMAIL: "Email",
  PHONE_NUMBER: "Teléfono intl.",
  ES_PHONE: "Teléfono ES",
  CREDIT_CARD: "Tarjeta",
};

export const ENTITY_LABELS_EN: Record<string, string> = {
  US_SSN: "SSN",
  US_ITIN: "ITIN",
  US_EIN: "EIN",
  US_ABA_ROUTING: "ABA Routing",
  US_PHONE: "US Phone",
  ES_DNI: "Spanish DNI",
  ES_NIE: "Spanish NIE",
  ES_CIF: "Spanish CIF",
  EU_IBAN: "EU IBAN",
  IBAN_CODE: "IBAN",
  ES_CCC: "Spanish CCC",
  PERSON: "Person",
  LOCATION: "Address / Location",
  EMAIL: "Email",
  PHONE_NUMBER: "Phone",
  ES_PHONE: "Spanish Phone",
  CREDIT_CARD: "Credit Card",
};

export function getEntityLabel(type: string, locale: "es" | "en" = "es"): string {
  if (locale === "en") {
    return ENTITY_LABELS_EN[type] ?? ENTITY_LABELS[type] ?? type;
  }
  return ENTITY_LABELS[type] ?? ENTITY_LABELS_EN[type] ?? type;
}

export const PLAYGROUND_ENTITY_TYPES: string[] = [
  "ES_DNI",
  "ES_NIE",
  "ES_CIF",
  "EU_IBAN",
  "ES_CCC",
  "US_SSN",
  "US_ITIN",
  "US_EIN",
  "US_ABA_ROUTING",
  "PERSON",
  "LOCATION",
  "EMAIL",
  "ES_PHONE",
  "US_PHONE",
  "PHONE_NUMBER",
  "CREDIT_CARD",
];

export type DocumentTemplateId =
  | "auto"
  | "nota_simple"
  | "factura"
  | "contrato"
  | "nomina"
  | "identidad"
  | "w9"
  | "us_invoice"
  | "w2_1099"
  | "custom";

export const SPANISH_DOCUMENT_TEMPLATES: Array<{
  id: DocumentTemplateId;
  label: string;
  icon: string;
  summary: string;
}> = [
  {
    id: "auto",
    label: "Automático",
    icon: "✨",
    summary: "Detecta el documento y extrae titulares, NIF/DNI, IBAN, importes y fechas.",
  },
  {
    id: "nota_simple",
    label: "Nota Simple",
    icon: "🏛️",
    summary: "Finca, CRU, titulares con NIF y %, notario, cargas e hipotecas.",
  },
  {
    id: "factura",
    label: "Factura / Recibo",
    icon: "🧾",
    summary: "Emisor, CIF, cliente, nº factura, base imponible, IVA, total e IBAN.",
  },
  {
    id: "contrato",
    label: "Contrato / Escritura",
    icon: "📑",
    summary: "Partes firmantes, DNI/CIF, objeto, cuantía, vigencia y obligaciones.",
  },
  {
    id: "nomina",
    label: "Nómina",
    icon: "💼",
    summary: "Empresa, CIF, trabajador, DNI, devengado bruto, deducciones y líquido.",
  },
  {
    id: "identidad",
    label: "DNI / NIE",
    icon: "🪪",
    summary: "Número de documento, nombre, apellidos, nacimiento, validez y domicilio.",
  },
  {
    id: "custom",
    label: "Personalizado",
    icon: "⚙️",
    summary: "Indica exactamente qué campos quieres obtener para tu ERP o API.",
  },
];

export const LLM_PROVIDERS = [
  { id: "anthropic", label: "Anthropic", defaultModel: "claude-haiku-5-5" },
  { id: "openai", label: "OpenAI", defaultModel: "gpt-4o-mini" },
  { id: "gemini", label: "Google Gemini", defaultModel: "gemini-2.5-flash" },
  { id: "groq", label: "Groq", defaultModel: "llama-3.3-70b-versatile" },
  { id: "mistral", label: "Mistral", defaultModel: "mistral-small-latest" },
  { id: "openrouter", label: "OpenRouter", defaultModel: "anthropic/claude-3.5-haiku" },
  { id: "ollama", label: "Ollama (local)", defaultModel: "llama3.1" },
  { id: "custom", label: "Endpoint propio", defaultModel: "" },
] as const;

export type BackendHealth = {
  status: "ok" | "degraded" | string;
  service: string;
  version: string;
  environment: string;
  nlp: {
    engine: string;
    models_loaded: string[];
    supported_languages: string[];
    default_entities: string[];
  };
  redis: {
    connected: boolean;
    backend: string;
  };
  vault: {
    cipher: string;
    ttl_seconds: number;
    retention: string;
  };
  llm?: {
    mode?: string;
    supported_providers?: string[];
    configured: boolean;
    model: string | null;
  };
  ocr?: {
    engine: string;
  };
};

export type BackendEntityInfo = {
  entity_type: string;
  score: number;
  occurrences: number;
  length: number;
};

export type BackendUsage = {
  characters_processed: number;
  entities_redacted: number;
  pages_processed: number;
  processing_time_ms: number;
};

export type PdfPageMetrics = {
  page: number;
  characters: number;
  entities: number;
};

export type RedactDocumentResponse = {
  redacted_text: string;
  mapping: Record<string, string>;
  source_type: "pdf" | "image";
  ocr_engine: string;
  ocr_pages: number;
  pages: PdfPageMetrics[];
  entities_found: Record<string, BackendEntityInfo>;
  audit_id: string;
  document_sha256: string;
  usage: BackendUsage;
};

export type AuditReceipt = {
  audit_id: string;
  timestamp: string;
  endpoint: string;
  document_sha256: string;
  source_type: "pdf" | "image";
  template: string;
  pages_processed: number;
  ocr_pages: number;
  ocr_engine: string;
  entities_total: number;
  entities_by_type: Record<string, number>;
  llm_provider: string;
  llm_model: string;
  zero_pii_sent: boolean;
  tokens_rehydrated: number;
  vault_session_id: string;
  vault_cipher: string;
  vault_status: "burned" | "active";
  burned_at: string | null;
  timings_ms: {
    ingest_ms: number;
    redact_ms: number;
    llm_ms: number;
    rehydrate_ms: number;
    total_ms: number;
  };
};

export type ExtractResponse = {
  session_id: string;
  session_status: "burned" | "active";
  source_type: "pdf" | "image";
  template: string;
  ocr_engine: string;
  ocr_pages: number;
  output_format: "json" | "markdown";
  extracted_text: string;
  extracted_data: unknown;
  redacted_document: string;
  redacted_output: string;
  pages: PdfPageMetrics[];
  entities_found: Record<string, BackendEntityInfo>;
  tokens_replaced: number;
  provider: string;
  model: string;
  usage: BackendUsage;
  audit: AuditReceipt;
};

export type ActiveSessionRow = {
  id: string;
  tokens: number;
  endpoint: string;
  createdAt: number;
  expiresAt: number;
};

export type DailyUsageRow = {
  date: string;
  calls: number;
  redactions: number;
  rehydrations: number;
  entities: number;
  characters: number;
  pages: number;
};

export type DashboardMetricsResponse = {
  generatedAt: number;
  health: BackendHealth;
  api_key_id: string;
  usage: {
    calls?: number;
    redactions?: number;
    rehydrations?: number;
    characters_processed?: number;
    pages_processed?: number;
    entities_redacted?: number;
    processing_time_ms?: number;
  };
  daily: DailyUsageRow[];
  by_type: Record<string, number>;
  active_sessions: ActiveSessionRow[];
  recent_audits: AuditReceipt[];
  limits: {
    rate_limit_per_minute: number;
    max_text_chars: number;
    max_pdf_mb: number;
    vault_ttl_seconds: number;
  };
  billing: {
    ready_for: string[];
    meter_event_name: string;
  };
};
